#!/usr/bin/env python3
"""changelog/CHANGELOG.md → changelog/CHANGELOG.pdf (HTML → LibreOffice без интерфейса) и проверка формата.

    .venv/bin/python .claude/skills/dev-changelog/build.py          # собрать PDF
    .venv/bin/python .claude/skills/dev-changelog/build.py --today  # сегодняшняя дата (utc_offset из config.json)
"""
import datetime
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "changelog" / "CHANGELOG.md"
PDF = SRC.with_suffix(".pdf")
# свой профиль LibreOffice: не конфликтует с другими запусками soffice
PROFILE = "file:///var/tmp/movie_db-lo-profile"
TAGS = {"Новое": "#2e7d32", "Улучшено": "#1565c0", "Исправлено": "#c62828"}
DATE = re.compile(r"(\d\d)\.(\d\d)\.(\d{4})")
# значков нет в шрифтах сервера (Liberation, OpenSymbol) — в PDF похожие из Liberation
GLYPHS = str.maketrans({"⏮": "|◄", "⏭": "►|"})

CSS = """
@page { size: A4; margin: 16mm 16mm 16mm 16mm }
body { font-family: 'Liberation Sans'; font-size: 10pt; color: #222 }
h1 { font-family: 'Liberation Sans'; font-size: 20pt; color: #8a5a12; margin: 0 }
.lead { font-size: 9pt; color: #555; margin: 3pt 0 0 }
.stamp { font-size: 8pt; color: #888; margin: 2pt 0 6pt }
h2 { font-family: 'Liberation Sans'; font-size: 13pt; color: #8a5a12; border-bottom: 1px solid #d9b77a;
     margin: 14pt 0 4pt }
li { margin: 0 0 4pt }
.note { font-size: 8pt; color: #777 }
code { font-family: 'Liberation Mono'; font-size: 9pt }
"""


def now():
    try:
        off = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["utc_offset"]
    except (OSError, ValueError, KeyError):
        off = 7
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=off)))


def inline(s):
    """Markdown внутри строки: `код`, **жирный**, _курсив_, [ссылка](url)."""
    codes = []
    s = s.translate(GLYPHS)

    def keep(m):
        codes.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
        return f"\0{len(codes) - 1}\0"

    s = re.sub(r"`([^`]+)`", keep, s)
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m.group(1))], s)


def parse(text):
    """→ заголовок, вводные абзацы, [(дата, [пункт])]; пункт — {"text", "note", "sub": [пункт]}."""
    title, intro, days = "", [], []
    para, item, last = [], None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        body = line.lstrip()
        indent = len(line) - len(body)
        if not body:
            if para:
                intro.append(" ".join(para))
                para = []
            continue
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            days.append((line[3:].strip(), []))
            item = last = None
        elif not days:
            para.append(body)
        elif indent == 0 and body.startswith("- "):
            item = last = {"text": body[2:], "note": "", "sub": []}
            days[-1][1].append(item)
        elif item and body.startswith("- "):
            last = {"text": body[2:], "note": "", "sub": []}
            item["sub"].append(last)
        elif last and body.startswith("_(") and body.endswith(")_"):
            # отступ 2 — пометка записи (и после вложенного списка), глубже — подпункта
            (item if indent <= 2 else last)["note"] = body[1:-1]
        elif last:
            last["text"] += " " + body
    if para:
        intro.append(" ".join(para))
    return title, intro, days


def check(days):
    """Предупреждения о формате: порядок и повторы дат, пометки у записей."""
    warn, prev = [], None
    for day, items in days:
        m = DATE.fullmatch(day)
        if not m:
            warn.append(f"заголовок «{day}» — не дата ДД.ММ.ГГГГ")
            continue
        d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if prev and d >= prev:
            warn.append(f"{day}: даты должны идти от новой к старой без повторов")
        prev = d
        if not items:
            warn.append(f"{day}: нет записей")
        for it in items:
            tag = re.match(r"\*\*(\w+):\*\*", it["text"])
            if not tag or tag.group(1) not in TAGS:
                warn.append(f"{day}: запись без пометки {'/'.join(TAGS)}: {it['text'][:60]}…")
    return warn


def render_item(it):
    text = it["text"]
    tag = re.match(r"\*\*(\w+):\*\*\s*", text)
    head = ""
    if tag and tag.group(1) in TAGS:
        # цвет — тегом font: LibreOffice не применяет CSS вида span.класс
        head = f'<font color="{TAGS[tag.group(1)]}"><b>{tag.group(1)}:</b></font> '
        text = text[tag.end():]
    out = f"<li>{head}{inline(text)}"
    if it["sub"]:
        out += "<ul>" + "".join(render_item(s) for s in it["sub"]) + "</ul>"
    if it["note"]:
        out += ("" if it["sub"] else "<br>") + f'<span class="note"><i>{inline(it["note"])}</i></span>'
    return out + "</li>"


def render(title, intro, days, stamp):
    parts = [f"<h1>{inline(title)}</h1>"]
    parts += [f'<p class="lead">{inline(p)}</p>' for p in intro]
    parts.append(f'<p class="stamp">Сформировано {stamp}</p>')
    for day, items in days:
        parts.append(f"<h2>{html.escape(day)}</h2><ul>" + "".join(render_item(i) for i in items) + "</ul>")
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body>{''.join(parts)}</body></html>")


def build():
    title, intro, days = parse(SRC.read_text(encoding="utf-8"))
    warn = check(days)
    page = render(title, intro, days, now().strftime("%d.%m.%Y %H:%M"))
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "CHANGELOG.html"
        src.write_text(page, encoding="utf-8")
        r = subprocess.run(["soffice", f"-env:UserInstallation={PROFILE}", "--headless",
                            "--infilter=HTML (StarWriter)", "--convert-to", "pdf:writer_pdf_Export",
                            "--outdir", tmp, str(src)], capture_output=True, text=True, timeout=300)
        out = Path(tmp) / "CHANGELOG.pdf"
        if not out.exists():
            sys.exit(f"LibreOffice не создал PDF:\n{r.stdout}{r.stderr}")
        shutil.move(out, PDF)
    pages = ""
    if shutil.which("pdfinfo"):
        info = subprocess.run(["pdfinfo", str(PDF)], capture_output=True, text=True).stdout
        m = re.search(r"^Pages:\s+(\d+)", info, re.M)
        pages = f", страниц: {m.group(1)}" if m else ""
    n = sum(len(items) for _, items in days)
    print(f"{PDF.relative_to(ROOT)}: дат {len(days)}, записей {n}{pages}")
    for w in warn:
        print("ВНИМАНИЕ:", w)
    return 1 if warn else 0


if __name__ == "__main__":
    if "--today" in sys.argv:
        print(now().strftime("%d.%m.%Y"))
        sys.exit(0)
    sys.exit(build())
