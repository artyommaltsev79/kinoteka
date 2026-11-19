"""Состояние живого сайта — только чтение: сервис, ответ сайта, ошибки в журнале, кто смотрит, память и диск.

    .venv/bin/python .claude/skills/movie-db-dev/scripts/health.py                  # всё (журнал — с запуска сервиса)
    .venv/bin/python .claude/skills/movie-db-dev/scripts/health.py --since "-6h"   # журнал за 6 часов
    .venv/bin/python .claude/skills/movie-db-dev/scripts/health.py --viewers       # только «можно ли перезапускать»

Код выхода: 0 — всё в порядке; 1 — сервис не работает или сайт не отвечает; 3 (с --viewers) — сейчас смотрят.
Перезапуск `systemctl restart movie-db` обрывает просмотр у всех — перед ним смотреть блок «Просмотр».
"""
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PORT = CFG.get("web_port", 8080)
OFFSET = timedelta(hours=CFG.get("utc_offset", 0))
OPEN_HOURS = 6  # «open» без «close» моложе этого — считаем, что плеер ещё открыт
NOISE = re.compile(r"ConnectionResetError|BrokenPipeError|ConnectionAbortedError|Connection reset by peer")


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout
    except OSError:
        return ""


def service():
    props = dict(line.split("=", 1) for line in sh("systemctl", "show", "movie-db", "-p",
                 "ActiveState,SubState,MainPID,ActiveEnterTimestamp,NRestarts").splitlines() if "=" in line)
    return props


def viewers():
    """Сеансы плеера: ffmpeg сайта сейчас + «open» без «close» в data/views.jsonl за последние часы."""
    out = []
    for line in sh("pgrep", "-a", "-x", "ffmpeg").splitlines():
        pid, _, cmd = line.partition(" ")
        src = re.search(r"-i\s+(\S+)", cmd)
        out.append(f"ffmpeg {pid}: {urllib.request.unquote(src.group(1))[-90:] if src else cmd[:90]}")
    now = datetime.now(timezone.utc).replace(tzinfo=None) + OFFSET
    sessions = {}
    path = ROOT / "data/views.jsonl"
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            tail = fh.readlines()[-400:]
        for line in tail:
            try:
                v = json.loads(line)
                t = datetime.strptime(v["t"], "%Y-%m-%d %H:%M:%S")
            except (ValueError, KeyError):
                continue
            if now - t < timedelta(hours=OPEN_HOURS) and v.get("sid"):
                sessions[v["sid"]] = (v, t)
    for v, t in sessions.values():
        if v.get("ev") == "open":
            ep = f" ({v['ep']})" if v.get("ep") else ""
            out.append(f"открыт плеер с {t:%H:%M}: «{v.get('title')}»{ep} — {v.get('pc')}")
    return out


def journal(since):
    text = sh("journalctl", "-u", "movie-db", "--since", since, "-o", "cat", "--no-pager")
    lines = text.splitlines()
    bad = [l for l in lines if re.search(r"Traceback|Exception|Error\b|Error\(|[Оо]шибка", l)]
    real = [l for l in bad if not NOISE.search(l)]
    return lines, bad, real


def main():
    only_viewers = "--viewers" in sys.argv
    since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else None
    code = 0

    if not only_viewers:
        print("Сервис movie-db")
        s = service()
        state = f"{s.get('ActiveState')}/{s.get('SubState')}"
        print(f"  {state}, PID {s.get('MainPID')}, запущен {s.get('ActiveEnterTimestamp') or '—'}, перезапусков systemd: {s.get('NRestarts')}")
        if s.get("ActiveState") != "active":
            code = 1
            print("  ВНИМАНИЕ: сервис не работает — `journalctl -u movie-db -n 50 --no-pager`")
        print(f"  Caddy: {sh('systemctl', 'is-active', 'caddy').strip() or '—'}")

        print(f"Сайт http://127.0.0.1:{PORT}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/status", timeout=5) as r:
                st = json.load(r)
            scan, quota = st.get("scan") or {}, st.get("quota") or {}
            print(f"  /api/status отвечает; обновление каталога: {'идёт' if scan.get('running') else 'не идёт'}"
                  f" (последнее {scan.get('finished') or '—'}, код {scan.get('code')})")
            print(f"  лимит API: использовано {quota.get('used')} из {quota.get('limit')}, запас сайта {quota.get('reserve')}")
        except OSError as e:
            code = 1
            print(f"  НЕ ОТВЕЧАЕТ: {e}")

        since = since or (s.get("ActiveEnterTimestamp") or "-1d")
        lines, bad, real = journal(since)
        print(f"Журнал с {since}: строк {len(lines)}, похожих на ошибки {len(bad)} (обрывы соединений клиентами — {len(bad) - len(real)})")
        for l in real[-12:]:
            print(f"  {l[:220]}")
        if real:
            print("  Подробно: journalctl -u movie-db --since '<время>' -o cat --no-pager | grep -n -B3 -A15 Traceback")

    print("Просмотр")
    v = viewers()
    for line in v:
        print(f"  {line}")
    print("  сейчас никто не смотрит — перезапуск никого не оборвёт" if not v else
          "  ВНИМАНИЕ: перезапуск оборвёт просмотр — подождать или предупредить пользователя")

    if not only_viewers:
        print("Ресурсы")
        mem = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
        print(f"  память: доступно {int(mem.get('MemAvailable', 0)) // 1024} МБ из {int(mem.get('MemTotal', 0)) // 1024} МБ"
              " (/tmp — tmpfs, это та же память)")
        for p in ("/", "/var/tmp", "/tmp"):
            u = shutil.disk_usage(p)
            print(f"  {p}: свободно {u.free // 2**30} ГБ из {u.total // 2**30} ГБ")

    if only_viewers and v:
        return 3
    return code


if __name__ == "__main__":
    sys.exit(main())
