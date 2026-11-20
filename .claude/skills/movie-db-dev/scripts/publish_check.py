"""Подготовка к публикации кода (GitHub, архив, передать другому человеку): что войдёт и нет ли в нём лишнего.

Только читает проект. Пишет только в папку из --stage (её создаёт сам; существующую непустую не трогает).

    PY=.venv/bin/python; P=.claude/skills/movie-db-dev/scripts/publish_check.py
    $PY $P                       # план: что войдёт, что исключено, что решает пользователь; поиск утечек
    $PY $P --with CLAUDE.md --with presentation     # добавить «спорное» в публикацию
    $PY $P --stage tmp/publish/movie_db             # собрать чистую копию + config.example.json + .gitignore
    $PY $P --scan tmp/publish/movie_db              # проверить уже собранную (и поправленную) копию целиком

Ищет: секреты из config.json (пароль шары, ключи API, хэши и ключи подписи админки и учёток) — точным совпадением;
домены из /etc/caddy/Caddyfile, имена учёток и компьютеров, адреса домашней сети, внешние IP, e-mail, пути
C:\\Users\\<имя>. Секреты в отчёте замаскированы. Код выхода 1, если найдены секреты.
"""
import ipaddress
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
# Своя настройка публикации — только здесь, сама не публикуется (в ней настоящие домен и имена):
# {"repo": "<владелец>/<имя>", "with": [что из ASK включать], "replace": [["было", "стало"], …]} — замены по порядку,
# слово из букв, цифр и дефиса заменяется только целиком (имя компьютера не трогает части других слов).
LOCAL_FILE = ROOT / ".claude/publish.local.json"
LOCAL = json.loads(LOCAL_FILE.read_text(encoding="utf-8")) if LOCAL_FILE.exists() else {}
TEXT_SUFFIXES = {".md", ".py", ".js", ".mjs", ".css", ".html", ".txt", ".json", ".yml", ".sh"}
TEXT_NAMES = {"Dockerfile", ".dockerignore"}  # текст без расширения — замены из publish.local.json и в них

# Что входит в публикацию по умолчанию — код и документация.
INCLUDE = ["movie_db.py", "server.py", "probe.py", "web", "docs", "README.md", "LICENSE", "changelog",
           "Dockerfile", "docker-compose.yml", ".dockerignore", "docker", ".github",
           ".claude/skills/dev-changelog", ".claude/skills/movie-db-dev"]
# Решает пользователь (--with): полезно, но содержит его инфраструктуру или снимки его коллекции.
ASK = {
    "CLAUDE.md": "правила для Claude — с доменом, адресами и путями этого дома; публиковать — после правки под пример",
    "presentation": "презентация и скриншоты — на них настоящая коллекция и учётки",
    "gallery": "скриншоты каталога",
    "overrides.json": "ручные исправления — список файлов коллекции; пример формата уже есть в README",
}
# Никогда: секреты, данные пользователя, кэш, личная история, временное.
NEVER = {
    "config.json": "пароль шары, ключи API, хэши паролей — вместо него config.example.json",
    "data": "отметки, позиции, журналы просмотров и входов, фото",
    "cache": "ответы Kinopoisk API и каталог — собираются заново",
    "reports": "отчёты по коллекции", "logs": "журналы прогонов", "tmp": "временное и резервные копии",
    "snapshots": "снимки перед изменениями", "check": "скриншоты пользователя",
    "NOTES.md": "личная история работы, адреса, имена", ".venv": "окружение Python",
    ".claude/settings.local.json": "локальные разрешения Claude",
    ".claude/publish.local.json": "что на что заменять при публикации — в нём настоящие домен и имена",
    ".claude/skills/frontend-skill": "чужой skill (frontend-design): его лицензия — в LICENSE.txt, которого в проекте нет",
}
SKIP_PARTS = {"__pycache__", ".git", "node_modules"}
# Имена учёток, совпадающие с обычными словами кода, не ищем — иначе каждая .test( в JS будет «утечкой».
COMMON_WORDS = {"test", "admin", "user", "guest", "demo", "home", "main", "root", "server", "storage"}
BINARY = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff", ".woff2", ".ttf", ".otf", ".ico"}
GITIGNORE = """config.json
overrides.json
data/
cache/
reports/
logs/
tmp/
snapshots/
check/
NOTES.md
.venv/
__pycache__/
*.bak*
.claude/settings.local.json
.claude/publish.local.json
kinoteka-data/
"""


def files_of(base, rel_paths):
    out = []
    for r in rel_paths:
        p = base / r
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            out += [f for f in sorted(p.rglob("*")) if f.is_file() and not SKIP_PARTS & set(f.parts) and ".bak" not in f.name]
    return out


def markers():
    """Что искать: (вид, regex, секрет ли). Всё берётся из config.json и Caddyfile — в скрипте личного нет."""
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    secret_values = [cfg.get("password"), *(cfg.get("api_keys") or []), cfg.get("api_key")]
    adm = cfg.get("admin") or {}
    secret_values += [adm.get("password"), adm.get("secret")]
    for u in (cfg.get("users") or {}).values():
        secret_values += [u.get("password"), u.get("secret")]
    out = [("секрет из config.json", re.compile(re.escape(s)), True) for s in secret_values if s and len(str(s)) >= 6]
    hashes = [h.split("$")[-1] for h in (adm.get("password"), *[u.get("password") for u in (cfg.get("users") or {}).values()]) if h]
    out += [("хэш пароля из config.json", re.compile(re.escape(h[:24])), True) for h in hashes if len(h) >= 24]

    names = set()
    if cfg.get("username"):
        names.add(cfg["username"])
    names |= set(cfg.get("users") or {}) | set(cfg.get("player_pcs") or {})
    try:  # имена компьютеров — из журнала просмотров (поле pc без « · снаружи»)
        with (ROOT / "data/views.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    pc = (json.loads(line).get("pc") or "").split(" · ")[0].strip()
                except ValueError:
                    continue
                if pc and not re.fullmatch(r"[\d.:]+", pc):
                    names.add(pc)
    except OSError:
        pass
    names = {n for n in names if isinstance(n, str) and len(n) >= 3 and n.lower() not in COMMON_WORDS}
    long_names = sorted(n for n in names if len(n) >= 5)
    short_names = sorted(n for n in names if len(n) < 5)  # короткие имена часто — обычные слова: только в кавычках
    if long_names:
        out.append(("имя учётки или компьютера", re.compile(r"(?<![\w.-])(" + "|".join(map(re.escape, long_names)) + r")(?![\w(-])"), False))
    if short_names:
        out.append(("имя учётки или компьютера", re.compile(r"(?<=[`'\"«])(" + "|".join(map(re.escape, short_names)) + r")(?=[`'\"»])"), False))

    domains = set()
    try:
        for line in Path("/etc/caddy/Caddyfile").read_text(encoding="utf-8").splitlines():
            if re.match(r"^\S.*\{\s*$", line):
                for host in re.findall(r"([a-z0-9-]+(?:\.[a-z0-9-]+)+)", line.lower()):
                    if re.search(r"\.[a-z]{2,}$", host):  # имя, а не IP
                        domains.add(".".join(host.split(".")[-2:]))
    except OSError:
        pass
    if domains:
        out.append(("домен этого дома", re.compile(r"(" + "|".join(map(re.escape, sorted(domains))) + r")\b", re.I), False))
    out.append(("e-mail", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b"), False))  # не «pkg@3.12.0»
    out.append(("путь с именем пользователя Windows", re.compile(r"[A-Za-z]:\\\\?Users\\\\?(?!Public|<|%|…)[^\\\s\"'<>]+", re.I), False))
    return out


IP_RE = re.compile(r"(?<![\w/.])(\d{1,3}(?:\.\d{1,3}){3})(?:/\d{1,2})?(?![\d.])")  # не «Chrome/142.0.0.0»
DOC_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def ip_kind(text):
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return None
    if ip.is_loopback or ip.is_unspecified or any(ip in n for n in DOC_NETS) or str(ip).endswith(".255"):
        return None
    if ip.is_private:
        return "адрес домашней сети"
    if ip.is_global:
        return "внешний IP"
    return None


def text_of(path):
    if path.suffix.lower() in BINARY:
        return None
    if path.suffix.lower() in (".pptx", ".docx", ".xlsx"):
        try:
            with zipfile.ZipFile(path) as z:
                return "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml"))
        except zipfile.BadZipFile:
            return None
    if path.suffix.lower() == ".pdf":
        if not shutil.which("pdftotext"):
            return None
        return subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True).stdout
    data = path.read_bytes()
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", "replace")


def scan(paths, base, marks):
    hits, unread = [], []
    for p in paths:
        text = text_of(p)
        if text is None:
            unread.append(p)
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for kind, rx, secret in marks:
                for m in rx.finditer(line):
                    shown = "(значение скрыто)" if secret else m.group(0)
                    hits.append((kind, secret, p.relative_to(base), i, shown, "" if secret else line.strip()[:140]))
            for m in IP_RE.finditer(line):
                kind = ip_kind(m.group(1))
                if kind:
                    hits.append((kind, False, p.relative_to(base), i, m.group(0), line.strip()[:140]))
    return hits, unread


def report(hits, unread, base):
    secrets_found = [h for h in hits if h[1]]
    by_kind = {}
    for h in hits:
        by_kind.setdefault(h[0], []).append(h)
    if not hits:
        print("Утечек не найдено.")
    for kind, items in sorted(by_kind.items(), key=lambda kv: (not kv[1][0][1], kv[0])):
        files = sorted({str(h[2]) for h in items})
        print(f"\n{'СЕКРЕТ' if items[0][1] else 'Проверить'} — {kind}: {len(items)} в {len(files)} файлах")
        for h in items[:12]:
            print(f"  {h[2]}:{h[3]}  {h[4]}  {h[5]}")
        if len(items) > 12:
            print(f"  … и ещё {len(items) - 12}; файлы: {', '.join(files[:15])}")
    if unread:
        print(f"\nНе прочитаны (картинки, шрифты) — посмотреть глазами, нет ли на них личного: {len(unread)}")
        dirs = sorted({str(p.parent.relative_to(base)) for p in unread})
        print("  " + ", ".join(dirs))
    return secrets_found


def config_example():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cfg.update(server="storage", username="<пользователь SMB>", password="<пароль SMB>",
               api_keys=["<ключ Kinopoisk API Unofficial>"], player_pcs={}, users={},
               home_nets=["192.168.1.0/24"], not_home=["192.168.1.1"])
    for k in ("admin", "api_key"):
        cfg.pop(k, None)
    return json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"


def anonymize(dest):
    """Замены из publish.local.json во всех текстовых файлах копии. Возвращает число изменённых файлов."""
    rules = [(re.compile(rf"(?<![\w-]){re.escape(a)}(?![\w-])") if re.fullmatch(r"[\w-]+", a) else None, a, b)
             for a, b in LOCAL["replace"]]
    n = 0
    for f in sorted(dest.rglob("*")):
        if not f.is_file() or f.suffix not in TEXT_SUFFIXES and f.name not in TEXT_NAMES or ".git" in f.parts:
            continue
        t0 = t = f.read_text(encoding="utf-8")
        for rx, a, b in rules:
            t = rx.sub(b, t) if rx else t.replace(a, b)
        if t != t0:
            f.write_text(t, encoding="utf-8")
            n += 1
    return n


def stage(dest, paths):
    dest = (ROOT / dest).resolve() if not Path(dest).is_absolute() else Path(dest)
    if dest == ROOT or ROOT in dest.parents and dest.parts[len(ROOT.parts)] != "tmp":
        sys.exit("Собирать копию можно в tmp/… проекта или вне проекта")
    if dest.exists() and any(dest.iterdir()):
        sys.exit(f"{dest} не пустая — выбрать другую папку")
    for p in paths:
        target = dest / p.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    (dest / "config.example.json").write_text(config_example(), encoding="utf-8")
    replaced = anonymize(dest) if LOCAL.get("replace") else 0
    (dest / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    print(f"Собрано в {dest}: файлов {len(paths)} + config.example.json + .gitignore"
          + (f"; замены из {LOCAL_FILE.name} — в {replaced} файлах" if LOCAL.get("replace") else ""))
    return dest


def main():
    args = sys.argv[1:]
    marks = markers()
    if "--scan" in args:
        base = Path(args[args.index("--scan") + 1]).resolve()
        paths = [f for f in sorted(base.rglob("*")) if f.is_file() and not SKIP_PARTS & set(f.parts)]
        print(f"Проверка {base}: файлов {len(paths)}")
        bad = [p for p in paths if p.name in ("config.json", "NOTES.md", "settings.local.json") or ".bak" in p.name
               or {"data", "cache", "logs", "reports"} & set(p.relative_to(base).parts[:1])]
        for p in bad:
            print(f"  НЕ ДОЛЖНО БЫТЬ: {p.relative_to(base)}")
        hits, unread = scan(paths, base, marks)
        return 1 if report(hits, unread, base) or bad else 0

    extra = [args[i + 1] for i, a in enumerate(args) if a == "--with" and i + 1 < len(args)]
    extra += [w for w in LOCAL.get("with", []) if w not in extra]
    include = INCLUDE + extra
    paths = files_of(ROOT, include)
    size = sum(p.stat().st_size for p in paths)
    print(f"Войдёт: {', '.join(include)} — файлов {len(paths)}, {size / 2**20:.1f} МБ (+ config.example.json, .gitignore)")
    print("Решает пользователь (--with <путь>):")
    for k, why in ASK.items():
        if k not in extra and (ROOT / k).exists():
            print(f"  {k} — {why}")
    print("Не публикуется никогда:")
    for k, why in NEVER.items():
        print(f"  {k} — {why}")
    other = sorted(p.name for p in ROOT.iterdir() if p.name not in set(include) | set(ASK) | set(NEVER) | {".claude", "__pycache__"})
    if other:
        print(f"Не учтено в списках (решить, куда отнести): {', '.join(other)}")

    hits, unread = scan(paths, ROOT, marks)
    secrets_found = report(hits, unread, ROOT)
    if "--stage" in args:
        dest = stage(args[args.index("--stage") + 1], paths)
        print(f"Дальше: поправить найденное в копии и проверить её: publish_check.py --scan {dest}")
    return 1 if secrets_found else 0


if __name__ == "__main__":
    sys.exit(main())
