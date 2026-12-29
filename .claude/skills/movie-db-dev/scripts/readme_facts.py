"""Сверка README.md с проектом — только чтение: цифры коллекции в шапке, поля config.json, файлы проекта и данных.

    .venv/bin/python .claude/skills/movie-db-dev/scripts/readme_facts.py

Печатает, что в README устарело или не упомянуто; править README — руками (Edit), по разделам из SKILL.md.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SP = r"[\s  ]"


def num(s):
    return float(re.sub(SP, "", s).replace(",", "."))


def thousands(n):
    """21455 → «21», 5506 → «5,5» — как в README («21 тыс.», «5,5 тыс.»)."""
    return f"{n / 1000:.0f}" if n >= 10000 else f"{n / 1000:.1f}".replace(".", ",")


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    flat = re.sub(SP + "+", " ", re.sub(r"\n>[ \t]?", " ", readme))  # цитата в шапке разбита на строки «> …»
    cat = json.loads((ROOT / "cache/catalog.json").read_text(encoding="utf-8"))
    films, series = cat["films"], cat["series"]
    persons = json.loads((ROOT / "cache/persons.json").read_text(encoding="utf-8"))
    facts = [
        ("фильмов", r"\*\*(\d[\d ]*) фильм", len(films)),
        ("сериалов", r"и (\d+) сериал", len(series)),
        ("файлов серий", r"\((\d[\d ]*) файл(?:а|ов)? серий", sum(len(s["files"]) for s in series)),
        ("ТБ (десятичных)", r"~(\d+) ТБ", round(sum(f.get("size") or 0 for e in films + series for f in e["files"]) / 1e12)),
        ("тыс. персон", r"\*\*(\d+(?:,\d)?) тыс\. персон", thousands(len(cat.get("persons") or {}))),
        ("тыс. с фото и биографией", r"у (\d+(?:,\d)?) тыс\. — фото", thousands(sum(1 for p in persons.values() if not p.get("missing")))),
        ("ручных подсказок", r"ручных подсказок — (\d+)", len(json.loads((ROOT / "overrides.json").read_text(encoding="utf-8")))),
    ]
    stale = 0
    print("Цифры в шапке README")
    for what, rx, now in facts:
        m = re.search(rx, flat)
        if not m:
            print(f"  ?          {what}: не нашёл в README (формулировка поменялась?) — сейчас {now}")
            stale += 1
        elif num(m.group(1)) != num(str(now)):
            print(f"  УСТАРЕЛО   {what}: в README {m.group(1)} — сейчас {now}")
            stale += 1
        else:
            print(f"  ok         {what}: {now}")

    def section(start, end):
        """Кусок README от метки start до метки end — чтобы `users` из таблицы config.json не считался папкой data/users."""
        a = readme.find(start)
        b = readme.find(end, a + 1)
        return readme[a:b] if a >= 0 else ""

    def missing(items, where, text):
        nonlocal stale
        lost = [i for i in items if f"`{i}" not in text and f"{i}`" not in text and f"/{i}" not in text]
        if lost:
            stale += len(lost)
            print(f"  НЕ В README ({where}): {', '.join(lost)}")
        else:
            print(f"  ok         {where}: всё упомянуто")

    print("Списки")
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    missing(sorted(cfg), "поля config.json — пример и таблица в «config.json»", section("### `config.json`", "\n### "))
    root_files = sorted(p.name for p in ROOT.glob("*.py"))
    web_files = sorted(p.name for p in (ROOT / "web").iterdir() if p.is_file())
    missing(root_files + web_files, "файлы — таблица «Файлы проекта»", section("### Файлы проекта", "\n### "))
    data_items = sorted(p.name for p in (ROOT / "data").iterdir() if not p.name.startswith("."))
    missing(data_items, "data/ — таблица «Пользовательские данные»", section("**Пользовательские данные", "\n### "))
    cache_items = sorted(p.name for p in (ROOT / "cache").glob("*.json") if not p.name.startswith("last_"))
    missing(cache_items, "cache/ — таблица «Кэш»", section("**Кэш (`cache/`)**", "Запись каталога"))
    print(f"\nИтог: расхождений {stale}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
