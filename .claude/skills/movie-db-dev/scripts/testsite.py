"""Тестовая копия сайта — для проверок, которые пишут данные (отметки, позиции, админка, учётки, вход снаружи).

Копия живёт в /var/tmp/movie-db-tests/site: свой config.json (порт 8095, ненастоящий ключ API, тестовые учётки),
копии data/ и cache/. Живой сайт и его данные она не трогает.

    PY=.venv/bin/python; T=.claude/skills/movie-db-dev/scripts/testsite.py
    $PY $T status              # запущена ли, чем код копии отличается от проекта
    $PY $T sync                # server.py, movie_db.py, probe.py, web/ из проекта → копия (config.json копии не трогается)
    $PY $T data                # свежие data/*.json(l) и cache/*.json с живого сайта → копия; тестовая data/users/ стирается
    $PY $T start | stop | restart
    $PY $T token <учётка>      # значение cookie kino_user для учётки из config.json копии (на 1 час)
    $PY $T init                # создать копию с нуля, если её нет (учётки Гость, Анна — админ, Мария; пароль test1234)

Запросы «снаружи»: на 127.0.0.1:8095 с заголовком `X-Forwarded-For: 203.0.113.24` (адрес вне дома)
и `Cookie: kino_user=<token>`; без заголовка запрос считается домашним.
"""
import hashlib
import hmac
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SITE = Path("/var/tmp/movie-db-tests/site")
PORT = 8095
CODE = ["server.py", "movie_db.py", "probe.py", "overrides.json"]
PY = ROOT / ".venv/bin/python"
FAKE_KEY = "0" * 32


def test_cfg():
    return json.loads((SITE / "config.json").read_text(encoding="utf-8"))


def live_cfg():
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def pid_on_port():
    out = subprocess.run(["ss", "-ltnpH", f"sport = :{PORT}"], capture_output=True, text=True).stdout
    m = re.search(r"pid=(\d+)", out)
    return int(m.group(1)) if m else None


def same(a, b):
    return a.exists() and b.exists() and a.read_bytes() == b.read_bytes()


def differences():
    diff = [f for f in CODE if not same(ROOT / f, SITE / f)]
    for f in sorted((ROOT / "web").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            r = f.relative_to(ROOT)
            if not same(f, SITE / r):
                diff.append(str(r))
    return diff


def status():
    if not SITE.exists():
        print(f"Копии нет: {SITE} — создать: testsite.py init")
        return 1
    pid = pid_on_port()
    print(f"Копия: {SITE}; сервер {'работает, PID ' + str(pid) if pid else 'не запущен'} (порт {PORT})")
    diff = differences()
    print("Код совпадает с проектом" if not diff else "Отличается от проекта: " + ", ".join(diff) + " → testsite.py sync")
    print("Учётки копии:", ", ".join(f"{n}{' (админ)' if u.get('admin') else ''}{' (своя история)' if u.get('own_history') else ''}"
                                      for n, u in (test_cfg().get("users") or {}).items()) or "нет")
    return 0


def sync():
    for f in CODE:
        shutil.copy2(ROOT / f, SITE / f)
    for f in sorted((ROOT / "web").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            dst = SITE / f.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
    print(f"Скопировано в копию: {', '.join(CODE)}, web/. Изменения server.py — после testsite.py restart")


def data():
    n = 0
    for sub, pattern in (("data", "*.json"), ("data", "*.jsonl"), ("cache", "*.json")):
        (SITE / sub).mkdir(exist_ok=True)
        for f in sorted((ROOT / sub).glob(pattern)):
            shutil.copy2(f, SITE / sub / f.name)
            n += 1
    if (SITE / "data/users").is_dir():
        shutil.rmtree(SITE / "data/users")
        print("Тестовая data/users/ (своя история тестовых учёток) стёрта")
    print(f"Данные с живого сайта скопированы: {n} файлов (фото персон — нет; config.json копии не тронут)")


def guard():
    """Не запускать копию, которая потратит лимит API живого сайта или займёт его порт."""
    t, live = test_cfg(), live_cfg()
    if t.get("web_port") == live.get("web_port") or t.get("web_port") != PORT:
        sys.exit(f"В config.json копии web_port {t.get('web_port')}, нужен {PORT}")
    shared = set(t.get("api_keys") or []) & set(live.get("api_keys") or [])
    if shared:
        sys.exit("В config.json копии настоящий ключ API — автодогрузка копии потратит лимит живого сайта. "
                 f"Заменить на {FAKE_KEY[:8]}…")


def start():
    guard()
    if pid := pid_on_port():
        print(f"Уже работает, PID {pid}")
        return 0
    log = (SITE / "server.log").open("w")
    p = subprocess.Popen([str(PY), "-u", "server.py"], cwd=SITE, stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        time.sleep(0.5)
        if p.poll() is not None:
            print(f"Сервер завершился с кодом {p.returncode}:\n{(SITE / 'server.log').read_text()[-2000:]}")
            return 1
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/status", timeout=2).read()
            print(f"Работает: http://127.0.0.1:{PORT}/ (PID {p.pid}, журнал {SITE / 'server.log'})")
            return 0
        except OSError:
            continue
    print(f"Не ответил за 30 с — см. {SITE / 'server.log'}")
    return 1


def stop():
    pid = pid_on_port()
    if not pid:
        print("Не запущен")
        return 0
    cwd = Path(f"/proc/{pid}/cwd").resolve()
    if cwd != SITE:
        sys.exit(f"Порт {PORT} занят процессом {pid} из {cwd} — это не тестовая копия, не трогаю")
    subprocess.run(["kill", str(pid)])
    for _ in range(20):
        time.sleep(0.25)
        if not pid_on_port():
            print(f"Остановлен (PID {pid})")
            return 0
    print(f"PID {pid} не завершился — проверить вручную")
    return 1


def token(name, kind="web"):
    u = (test_cfg().get("users") or {}).get(name)
    if not u:
        sys.exit(f"В config.json копии нет учётки «{name}»")
    exp = int(time.time()) + 3600
    sig = hmac.new(u["secret"].encode(), f"{kind}|{name}|{exp}".encode(), hashlib.sha256).hexdigest()
    print(f"{exp}.{sig}.{urllib.parse.quote(name, safe='')}")


def hash_password(pw):
    salt = secrets.token_hex(8)  # формат — как hash_password() в server.py
    return f"pbkdf2_sha256${salt}${hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 200_000).hex()}"


def init():
    if SITE.exists():
        sys.exit(f"{SITE} уже есть — для обновления: sync и data")
    SITE.mkdir(parents=True)
    (SITE / "reports").mkdir()  # своя папка: «Сформировать отчёт» в копии не пишет в reports/ проекта
    (SITE / "tmp").mkdir()
    sync()
    data()
    cfg = live_cfg()
    cfg.pop("admin", None)  # админка копии — admin / admin
    cfg.update(web_port=PORT, api_keys=[FAKE_KEY], users={
        name: {"password": hash_password("test1234"), "secret": secrets.token_hex(16), **flags}
        for name, flags in (("Гость", {}), ("Анна", {"admin": True}), ("Мария", {}))})
    (SITE / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Создан config.json копии: порт 8095, ключ API ненастоящий, учётки Гость / Анна (админ) / Мария, пароль test1234")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "init":
        return init()
    if not SITE.exists():
        sys.exit(f"Копии нет: {SITE} — создать: testsite.py init")
    if cmd == "status":
        return status()
    if cmd == "sync":
        return sync()
    if cmd == "data":
        return data()
    if cmd == "start":
        return start()
    if cmd == "stop":
        return stop()
    if cmd == "restart":
        return stop() or start()
    if cmd == "token" and len(sys.argv) > 2:
        return token(sys.argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main() or 0)
