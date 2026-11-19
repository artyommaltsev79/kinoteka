"""Проверка ошибок в коде и файлах проекта — только чтение, ничего не пишет (без __pycache__).

    .venv/bin/python .claude/skills/movie-db-dev/scripts/check.py          # всё
    .venv/bin/python .claude/skills/movie-db-dev/scripts/check.py --quick  # только синтаксис Python/JS

Что проверяет:
  1. Python — синтаксис (compile) и неизвестные имена (опечатки вида positons_out) по всему файлу.
  2. JS — синтаксис web/*.js как ES-модулей и встроенных <script> в web/*.html.
     `node --check web/app.js` для этого НЕ годится: на файле с import он молча отвечает «ок» даже на битый код.
  3. Ссылки /static/… из web/ на существующие файлы; баланс скобок в CSS.
  4. JSON: config.json (обязательные поля, без вывода значений), overrides.json (повторы ключей!), data/, cache/.
  5. Относительные ссылки в README.md, CLAUDE.md, docs/*.md.
  6. Changelog: формат (как в build.py) и не устарел ли PDF.
Итог: OK / ВНИМАНИЕ / ОШИБКА; код выхода 1 при ошибках.
"""
import ast
import builtins
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # build.py из dev-changelog грузится модулем — без __pycache__ рядом с ним
ROOT = Path(__file__).resolve().parents[4]
PY_FILES = ["movie_db.py", "server.py", "probe.py", "web/kinoteka-proxy.py"]
JS_FILES = ["web/app.js", "web/search.js"]
CONFIG_REQUIRED = ["server", "username", "password", "api_keys", "daily_limit", "sources", "web_port"]

errors, warnings = [], []


def ok(msg):
    print(f"  OK         {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"  ВНИМАНИЕ   {msg}")


def fail(msg):
    errors.append(msg)
    print(f"  ОШИБКА     {msg}")


def rel(p):
    return str(Path(p).relative_to(ROOT)) if Path(p).is_absolute() else str(p)


# ---------- Python ----------

def unknown_names(tree):
    """Имена, которые читаются, но нигде в файле не определены (грубо: без учёта областей видимости)."""
    defined = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__builtins__"}
    used = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            (used.append(n) if isinstance(n.ctx, ast.Load) else defined.add(n.id))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(n.name)
        elif isinstance(n, ast.arg):
            defined.add(n.arg)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                defined.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            defined.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            defined.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            defined.add(n.name)
    return [n for n in used if n.id not in defined]


def check_python(lint=True):
    print("Python")
    files = [ROOT / f for f in PY_FILES] + sorted((ROOT / ".claude/skills").glob("*/**/*.py"))
    for path in files:
        if not path.exists():
            warn(f"{rel(path)}: файла нет")
            continue
        src = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src, filename=str(path))
            compile(tree, str(path), "exec")
        except SyntaxError as e:
            fail(f"{rel(path)}:{e.lineno}: {e.msg}")
            continue
        bad = unknown_names(tree) if lint else []
        for n in bad[:10]:
            fail(f"{rel(path)}:{n.lineno}: неизвестное имя «{n.id}» (опечатка или забытый import?)")
        if not bad:
            ok(rel(path))


# ---------- JS / HTML / CSS ----------

def node_check(code, module, label):
    r = subprocess.run(["node", f"--input-type={'module' if module else 'commonjs'}", "--check"],
                       input=code, capture_output=True, text=True)
    if r.returncode:
        err = re.sub(r"\x1b\[[0-9;]*m", "", r.stderr)
        where = re.search(r"^\[stdin\]:(\d+)", err, re.M)
        what = re.search(r"^\w*Error\b.*$", err, re.M)
        fail(f"{label}{':' + where.group(1) if where else ''}: {(what.group(0) if what else err.strip())[:200]}")
    else:
        ok(label)


def check_web():
    print("Веб (web/)")
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        warn("node не найден — синтаксис JS не проверен")
        return
    for f in JS_FILES:
        node_check((ROOT / f).read_text(encoding="utf-8"), True, f)
    for html in sorted((ROOT / "web").glob("*.html")):
        text = html.read_text(encoding="utf-8")
        for i, m in enumerate(re.finditer(r"<script(?P<attrs>[^>]*)>(?P<code>.*?)</script>", text, re.S), 1):
            if "src=" in m.group("attrs") or not m.group("code").strip():
                continue
            line = text.count("\n", 0, m.start("code")) + 1
            node_check(m.group("code"), "module" in m.group("attrs"), f"{rel(html)} (<script> со строки {line})")


def check_static_refs():
    print("Ссылки /static/ и CSS")
    missing = set()
    for f in sorted((ROOT / "web").glob("*")):
        if f.suffix not in (".html", ".js", ".css", ".txt"):
            continue
        for m in re.finditer(r"/static/([\w./-]+\.\w+)", f.read_text(encoding="utf-8", errors="replace")):
            if not (ROOT / "web" / m.group(1)).exists():
                missing.add(f"{rel(f)} → /static/{m.group(1)}")
    for m in sorted(missing):
        fail(f"нет файла: {m}")
    if not missing:
        ok("все /static/… ведут на файлы в web/")
    css = re.sub(r"/\*.*?\*/", "", (ROOT / "web/style.css").read_text(encoding="utf-8"), flags=re.S)
    css = re.sub(r"\"(\\.|[^\"\\])*\"|'(\\.|[^'\\])*'", '""', css)
    depth = 0
    for i, line in enumerate(css.splitlines(), 1):
        depth += line.count("{") - line.count("}")
        if depth < 0:
            fail(f"web/style.css:{i}: лишняя «}}»")
            break
    else:
        (fail(f"web/style.css: не закрыто «{{»: {depth}") if depth else ok("web/style.css: скобки сбалансированы"))


# ---------- JSON ----------

def load_strict(path):
    """JSON с проверкой повторов ключей (повтор молча перетирает запись — так теряли исправления в overrides.json)."""
    dupes = []

    def hook(pairs):
        seen = {}
        for k, v in pairs:
            if k in seen:
                dupes.append(k)
            seen[k] = v
        return seen

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=hook), dupes


def check_json():
    print("JSON")
    cfg_path = ROOT / "config.json"
    if not cfg_path.exists():
        fail("config.json нет — сайт и сканер не запустятся")
    else:
        try:
            cfg, dupes = load_strict(cfg_path)
            lost = [k for k in CONFIG_REQUIRED if k not in cfg]
            (fail(f"config.json: нет полей {', '.join(lost)}") if lost else ok("config.json: обязательные поля на месте"))
            if dupes:
                fail(f"config.json: повторяются ключи {', '.join(sorted(set(dupes)))}")
        except ValueError as e:
            fail(f"config.json: не JSON — {e}")
    problems = 0
    for path in [ROOT / "overrides.json"] + sorted((ROOT / "data").glob("*.json")) + sorted((ROOT / "cache").glob("*.json")):
        if not path.exists():
            continue
        try:
            _, dupes = load_strict(path)
        except ValueError as e:
            problems += 1
            fail(f"{rel(path)}: не JSON — {e}")
            continue
        if dupes:
            problems += 1
            fail(f"{rel(path)}: повторяются ключи (действует последний): {', '.join(sorted(set(dupes))[:5])}")
    for path in sorted((ROOT / "data").glob("*.jsonl")):
        with path.open(encoding="utf-8") as fh:
            bad = [i for i, line in enumerate(fh, 1) if line.strip() and not _is_json(line)]
        if bad:
            problems += 1
            warn(f"{rel(path)}: битые строки {bad[:5]}")
    if not problems:
        ok("overrides.json, data/*.json(l), cache/*.json читаются, повторов ключей нет")


def _is_json(line):
    try:
        json.loads(line)
        return True
    except ValueError:
        return False


# ---------- Документация ----------

def check_docs():
    print("Документация")
    files = [ROOT / "README.md", ROOT / "CLAUDE.md"] + sorted((ROOT / "docs").glob("*.md"))
    bad = 0
    for md in files:
        if not md.exists():
            continue
        text = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.S)
        for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)\)", text):
            target = m.group(1).split("#")[0]
            if not target or re.match(r"[a-z]+:", target):
                continue
            if not (md.parent / target).exists():
                bad += 1
                fail(f"{rel(md)}: ссылка на несуществующий {target}")
    if not bad:
        ok("относительные ссылки в README.md, CLAUDE.md, docs/*.md ведут на файлы")
    spec = importlib.util.spec_from_file_location("cl_build", ROOT / ".claude/skills/dev-changelog/build.py")
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _, _, days = mod.parse(mod.SRC.read_text(encoding="utf-8"))
        problems = mod.check(days)
        for p in problems:
            warn(f"changelog: {p}")
        if not problems:
            ok(f"changelog: формат в порядке (дат {len(days)})")
        if mod.PDF.exists() and mod.PDF.stat().st_mtime < mod.SRC.stat().st_mtime:
            warn("changelog/CHANGELOG.pdf старше CHANGELOG.md — пересобрать: .venv/bin/python .claude/skills/dev-changelog/build.py")
    except Exception as e:  # noqa: BLE001 — проверка не должна падать из-за changelog
        warn(f"changelog не проверен: {e}")


def main():
    quick = "--quick" in sys.argv
    check_python(lint=not quick)
    check_web()
    if not quick:
        check_static_refs()
        check_json()
        check_docs()
    print()
    print(f"Итог: ошибок {len(errors)}, предупреждений {len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
