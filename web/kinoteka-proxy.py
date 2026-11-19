"""Прокси Кинотеки на компьютере зрителя: совместимое видео (H.264, HDR → SDR) делает видеокарта этого компьютера, а не
сервер — в исходном размере (4K) и без нагрузки на сервер. В Windows — приложение со значком в трее.

Плеер сайта (в админке у компьютера — «Новый + прокси ПК») спрашивает http://<адрес компьютера>:47800/hello; ответил —
совместимое видео берёт отсюда: /transcode/<файл>?<как у сервера>, субтитры этого потока — /subs/<сеанс>/<дорожка>.vtt.
Команду ffmpeg собирает сервер (/api/proxy/cmd — под кодер и перевод HDR, найденные здесь при запуске проверками
/api/proxy/tests), файл ffmpeg читает с сервера (/stream) — по той же схеме, что и прокси: --server https://… —
по https (ffmpeg BtbN для Windows собран с TLS), http://… — по http (прокси до версии 3). Адрес для плеера — сетевой,
не 127.0.0.1: Chrome не пускает страницы http:// с адресов сети к 127.0.0.1 (Local Network Access), а между адресами
сети — пускает (и со страницы по https — к IP из частных сетей). Соединения не с этого компьютера — отказ.

Значок в трее (Windows, ctypes — без сторонних библиотек): серый — проверяет видеокарту или нет связи с сайтом, жёлтый —
готов, зелёный — идёт поток, красный — работать не может. Меню: «Состояние…», «О программе…» (видеокарта, драйвер,
ffmpeg, все проверки и вывод), «Проверить видеокарту заново», «Открыть сайт», «Журнал», «Запускать при входе в Windows»,
«Выход».

Только стандартная библиотека Python 3.9+. Ставится настройкой web/kinoteka-proxy-setup.txt (Windows: Python и
ffmpeg — в %LOCALAPPDATA%\\Kinoteka\\proxy, ярлык «Кинотека прокси» в меню «Пуск»; запуск при входе в Windows —
галочкой в меню значка, по умолчанию выключен — решение пользователя).
  pythonw kinoteka-proxy.py --server https://kino.example.ru [--ffmpeg ffmpeg.exe] [--enc h264_nvenc] [--pipe opencl] [--no-tray]
"""
import argparse
import json
import os
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = 6
PORT = 47800
MAX_RUNS = 2  # потоков ffmpeg сразу: просмотр и переход (новый поток раньше, чем закрыт старый)
SUBS_KEEP = 6 * 3600
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: ffmpeg без окна консоли
ENC_NAMES = {"h264_nvenc": "NVENC (NVIDIA)", "h264_qsv": "Quick Sync (Intel)", "h264_amf": "AMF (AMD)", "libx264": "процессор (libx264)"}
PIPE_NAMES = {"opencl": "OpenCL", "placebo": "libplacebo (Vulkan)", "cpu": "процессор"}

# Корневые сертификаты Let's Encrypt (ISRG Root X1 до 2035, X2 до 2040) — в дополнение к хранилищу Windows: сайт по
# https проверяется, даже если Windows их ещё не скачала (Python берёт из хранилища только то, что там уже лежит, а
# Chrome своими проверками его не пополняет)
LE_ROOTS = """\
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
"""
TLS = ssl.create_default_context()
TLS.load_verify_locations(cadata=LE_ROOTS)

ARGS = None
HOME = Path(__file__).resolve().parent
SUBS_DIR = HOME / "subs"
LOG_PATH = HOME / "proxy.log"
caps = {}  # {"enc": кодер, "pipe": перевод HDR} — после проверок; пусто — ещё проверяем (или сервер недоступен)
checks = {}  # для /hello: видеокарты (по Vulkan) и почему не прошли проверки — «нет NVENC» надо понимать, почему
info = {  # для «О программе» и «Состояния»
    "started": time.time(), "phase": "check", "note": "проверяю видеокарту…", "server_ok": None, "server_err": "",
    "gpu": [], "drivers": [], "ffmpeg": "", "results": {}, "streams_total": 0, "bytes_total": 0, "last_error": "",
}
streams = {}  # ffmpeg → что отдаёт: файл, откуда, сколько, когда писал
runs = {}  # ffmpeg → время последней записи в поток
sessions = {}  # сеанс плеера (sid) → его ffmpeg
lock = threading.Lock()
detecting = threading.Lock()
TRAY = None


def log(*parts):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *parts, file=sys.stderr, flush=True)


def notify():
    """Состояние поменялось — значку в трее обновиться (из любого потока)."""
    if TRAY:
        TRAY.post_refresh()


def server_get(path):
    try:
        with urllib.request.urlopen(ARGS.server + path, timeout=30, context=TLS) as r:
            data = json.loads(r.read().decode("utf-8"))
        info.update(server_ok=True, server_err="")
        return data
    except urllib.error.HTTPError:
        info.update(server_ok=True, server_err="")  # сервер ответил — связь есть, ошибка — в самом ответе
        raise
    except (OSError, ValueError) as err:
        info.update(server_ok=False, server_err=str(err))
        raise


def run_quiet(cmd, timeout=60):
    """(код, stdout, stderr) команды без окна консоли; не запустилась — (None, "", ошибка)."""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired) as err:
        return None, "", str(err)


def drivers():
    """Видеоадаптеры и версии драйверов (Windows): у NVIDIA из версии Windows (32.0.15.8097) — привычная (580.97)."""
    if os.name != "nt":
        return []
    code, out, _ = run_quiet(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + '|' + $_.DriverVersion }"])
    rows = []
    for line in out.splitlines():
        name, _, ver = line.strip().partition("|")
        if not name:
            continue
        digits = "".join(ver.split(".")[2:])[-5:]
        nv = f" (NVIDIA {digits[:3]}.{digits[3:]})" if "NVIDIA" in name.upper() and len(digits) == 5 else ""
        rows.append(f"{name} — драйвер {ver}{nv}")
    return rows


def detect():
    """Какие кодер и перевод HDR работают на этой видеокарте: проверки — с сервера, все (для «О программе»), берётся
    первая сработавшая по порядку. Сервер недоступен (компьютер только включился, сеть ещё не поднялась) — повтор через 15 с."""
    if not detecting.acquire(blocking=False):
        return
    try:
        if not caps:
            info.update(phase="check", note="проверяю видеокарту…")
        notify()
        while True:
            try:
                tests = server_get("/api/proxy/tests")
                break
            except (OSError, ValueError) as err:
                log("сервер недоступен:", err)
                if not caps:
                    info.update(phase="check", note=f"нет связи с сайтом {ARGS.server}")
                    notify()
                time.sleep(15)
        _, _, err = run_quiet([ARGS.ffmpeg, "-hide_banner", "-v", "verbose", "-init_hw_device", "vulkan", "-f", "lavfi",
                               "-i", "nullsrc", "-frames:v", "1", "-f", "null", "-"])
        gpu = re.findall(r"\]\s+\d+: (.+?) \(0x[0-9a-f]+\)\s*$", err, re.M)  # «GPU listing: 0: NVIDIA GeForce … (discrete)»
        _, out, _ = run_quiet([ARGS.ffmpeg, "-hide_banner", "-version"])
        info.update(gpu=gpu, drivers=drivers(), ffmpeg=(out.splitlines() or [""])[0].split(" Copyright")[0])
        log("видеокарты:", gpu, info["drivers"], info["ffmpeg"])
        found, results, failed = {}, {}, {"gpu": gpu}
        for kind in ("enc", "pipe"):
            want = getattr(ARGS, kind)
            results[kind] = []
            for name, args in tests[kind]:
                if want and name != want:
                    continue
                code, _, err = run_quiet([ARGS.ffmpeg, *args])
                ok, why = code == 0, " | ".join(err.strip().splitlines()[:2])[:400]  # причина — первой строкой
                log(f"проверка {kind} {name}:", "есть" if ok else f"нет — {why}")
                results[kind].append((name, ok, why))
                if ok:
                    found.setdefault(kind, name)
                else:
                    failed[name] = why
        info["results"] = results
        checks.clear()
        checks.update(failed)
        if len(found) < 2:
            log("ffmpeg не прошёл проверки — прокси не работает:", ARGS.ffmpeg)
            caps.clear()
            info.update(phase="error", note="ffmpeg не прошёл проверки — подробности в «О программе»")
        else:
            caps.clear()
            caps.update(found)
            info.update(phase="ready", note="")
            log("готов:", caps)
    finally:
        detecting.release()
        notify()


def clean_leftovers():
    """При запуске — всё от прошлого запуска: его потоков уже нет, а без этого папки субтитров сеансов лежали до
    первого потока с субтитрами, а списки клипов Blu-ray (concat-*.ffconcat) — навсегда, если прокси закрыли посреди
    потока. Файлы, которые ещё держит оставшийся ffmpeg, Windows удалить не даст — они пропускаются. Сколько убрано."""
    n = 0
    for d in SUBS_DIR.glob("*") if SUBS_DIR.exists() else []:
        shutil.rmtree(d, ignore_errors=True)
        n += not d.exists()
    for f in HOME.glob("concat-*.ffconcat"):
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n


def clean_subs():
    """Перед потоком с субтитрами — папки сеансов, не менявшиеся SUBS_KEEP (идущим это не мешает)."""
    now = time.time()
    for d in SUBS_DIR.glob("*") if SUBS_DIR.exists() else []:
        try:
            if now - d.stat().st_mtime > SUBS_KEEP:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


class Server(ThreadingHTTPServer):
    """Порт — только одному прокси. HTTPServer включает SO_REUSEADDR, а в Windows он, в отличие от Linux, пускает второй
    процесс на занятый порт: второй запуск не видел первого и работал рядом. SO_EXCLUSIVEADDRUSE — никого больше не пускает."""
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        """Клиент оборвал соединение, пока прокси ждал на нём следующий запрос (HTTP/1.1 держит его открытым): в Windows
        закрытие окна PowerShell после установки или вкладки — сброс (WinError 10054), и socketserver писал трассу в
        журнал. Это не ошибка — молча; остальное — в журнал, как раньше."""
        if isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        log(f"ошибка соединения с {client_address[0]}:", traceback.format_exc())


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def mine(self):
        """Соединение с этого же компьютера: с адреса, на который пришло (страница обращается к сетевому адресу),
        с любого другого адреса этого компьютера (несколько сетевых карт, VPN) или 127.0.0.1."""
        peer = self.client_address[0].removeprefix("::ffff:")
        if peer in ("127.0.0.1", "::1") or peer == self.connection.getsockname()[0].removeprefix("::ffff:"):
            return True
        try:
            return peer in {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None)}
        except OSError:
            return False

    def cors(self):
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "*")
        self.send_header("Access-Control-Expose-Headers", "X-Vtt-Size")
        self.send_header("Vary", "Origin")

    def reply(self, status, body, ctype="application/json; charset=utf-8", headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.send_header("Access-Control-Allow-Methods", "GET")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(url.query)
        if not self.mine():
            log(f"отказ: {self.client_address[0]} → {self.connection.getsockname()[0]} {url.path}")
            return self.reply(403, {"error": "Прокси — только для этого компьютера"})
        try:
            if url.path == "/hello":  # плеер открыт — ищет прокси
                log(f"плеер ищет прокси: {self.headers.get('Origin') or 'без Origin'}, {self.client_address[0]}",
                    "— готов" if caps else "— ещё проверяю видеокарту")
                return self.reply(200, {"v": VERSION, **caps, "checks": checks} if caps
                                  else {"v": VERSION, "error": info["note"] or "ещё проверяю видеокарту", "checks": checks})
            if url.path.startswith("/transcode/"):
                return self.transcode(url.path[len("/transcode/"):], url.query)
            if m := re.fullmatch(r"/subs/([a-z0-9]{6,32})/(\d+)\.vtt", url.path):
                return self.subs(m[1], m[2], qs)
            self.reply(404, {"error": "Не найдено"})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def transcode(self, key, query):
        """Поток как /transcode сервера: ffmpeg по команде сервера, вывод — в ответ до закрытия соединения. Заголовки —
        после первых данных: не запустился (видеокарта, сеть) — плееру ошибка, и он возьмёт поток с сервера."""
        if not caps:
            return self.reply(503, {"error": "Прокси ещё проверяет видеокарту"})
        q = urllib.parse.parse_qs(query)
        sid = (q.get("sid") or [""])[0]
        sid = sid if re.fullmatch(r"[a-z0-9]{6,32}", sid) else None
        enc, pipe = caps["enc"], caps["pipe"]
        try:
            cmd = server_get(f"/api/proxy/cmd/{key}?{query}&{urllib.parse.urlencode({'enc': enc, 'pipe': pipe})}")
        except urllib.error.HTTPError as err:
            try:
                text = json.loads(err.read().decode("utf-8")).get("error")
            except ValueError:
                text = None
            info["last_error"] = f"{time.strftime('%H:%M')} — сайт: {text or err.code}"
            return self.reply(502, {"error": text or f"Сервер ответил {err.code}"})
        except (OSError, ValueError) as err:
            info["last_error"] = f"{time.strftime('%H:%M')} — нет связи с сайтом: {err}"
            notify()
            return self.reply(502, {"error": f"Сервер недоступен: {err}"})
        args, tmp = cmd["args"], None
        if cmd.get("concat"):
            tmp = HOME / f"concat-{sid or os.getpid()}-{time.monotonic_ns()}.ffconcat"
            tmp.write_text(cmd["concat"], encoding="utf-8")
            args = [str(tmp) if a == "{CONCAT}" else a for a in args]
        if sid and any("{SUBS}" in a for a in args):
            clean_subs()
            (SUBS_DIR / sid).mkdir(parents=True, exist_ok=True)
            args = [a.replace("{SUBS}", (SUBS_DIR / sid).as_posix()) for a in args]
        t0 = time.monotonic()
        proc = subprocess.Popen([ARGS.ffmpeg, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        err = []
        threading.Thread(target=lambda: err.extend(proc.stderr.read().decode(errors="replace").splitlines()[-5:]),
                         daemon=True).start()
        with lock:
            if sid and (old := sessions.get(sid)) and old.poll() is None:
                old.kill()
            if sid:
                sessions[sid] = proc
            runs[proc] = time.monotonic()
            while len(runs) > MAX_RUNS:  # брошенный поток — тот, что дольше всех не писал (пауза), а не самый старый
                idle = min(runs, key=runs.get)
                del runs[idle]
                idle.kill()
        path = urllib.parse.unquote(key)
        try:
            at = float((q.get("t") or ["0"])[0])
        except ValueError:
            at = 0.0
        st = {"path": path, "at": at, "what": cmd.get("what") or "", "enc": enc, "pipe": pipe, "start": time.time(),
              "bytes": 0, "last": time.monotonic()}
        sent = 0
        try:
            first = proc.stdout.read1(1 << 16)
            if not first:
                proc.wait()
                time.sleep(0.2)  # дочитать ошибку
                log("ffmpeg не запустился:", key, " | ".join(err))
                info["last_error"] = f"{time.strftime('%H:%M')} — ffmpeg не запустился: {' | '.join(err[-2:]) or 'без ошибки'}"
                return self.reply(502, {"error": "ffmpeg на компьютере не запустился: " + (" | ".join(err[-2:]) or "без ошибки")})
            self.send_response(200)
            self.cors()
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            log(f"поток {path} ({enc}, {pipe}): начало за {time.monotonic() - t0:.1f} с")
            with lock:
                streams[proc] = st
            notify()
            chunk = first
            while chunk:
                self.wfile.write(chunk)
                sent += len(chunk)
                st["bytes"], st["last"] = sent, time.monotonic()
                runs[proc] = st["last"]
                chunk = proc.stdout.read1(1 << 16)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            proc.kill()
            proc.wait()
            with lock:
                runs.pop(proc, None)
                if streams.pop(proc, None):
                    info["streams_total"] += 1
                    info["bytes_total"] += sent
                if sid and sessions.get(sid) is proc:
                    del sessions[sid]
            if tmp:
                tmp.unlink(missing_ok=True)
            if sent:
                log(f"поток закрыт: {sent >> 20} МБ за {time.monotonic() - t0:.0f} с", " | ".join(err))
            notify()

    def subs(self, sid, track, qs):
        """Субтитры сеанса с байта ?from=N — только новое (файл растёт, пока идёт поток); как /subs сервера."""
        try:
            pos = max(0, int((qs.get("from") or ["0"])[0]))
            with open(SUBS_DIR / sid / f"{track}.vtt", "rb") as fh:
                size = fh.seek(0, os.SEEK_END)
                fh.seek(min(pos, size))
                data = fh.read()
        except (OSError, ValueError):
            return self.reply(404, {"error": "Субтитров нет"})
        self.reply(200, data, "text/vtt; charset=utf-8", {"X-Vtt-Size": str(size)})


# ---------------------------------------------------------------- тексты для значка

def clock(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def size_text(b):
    return f"{b / (1 << 30):.1f} ГБ".replace(".", ",") if b >= 1 << 30 else f"{b >> 20} МБ"


def phase():
    """Цвет значка: stream — идёт поток, ready — готов, error — не может работать, check — проверяет / нет связи."""
    return "stream" if streams else "ready" if caps else info["phase"] if info["phase"] == "error" else "check"


def how():
    return f"кодер — {ENC_NAMES.get(caps['enc'], caps['enc'])}, HDR → SDR — {PIPE_NAMES.get(caps['pipe'], caps['pipe'])}" if caps else ""


def tip_text():
    """Подсказка значка (до 127 знаков)."""
    ph = phase()
    if ph == "stream":
        with lock:
            ss = list(streams.values())
        name = Path(ss[0]["path"]).name
        paused = all(time.monotonic() - s["last"] > 5 for s in ss)
        text = f"Кинотека прокси: {'запас набран' if paused else 'поток'} — {name}" + (f" и ещё {len(ss) - 1}" if len(ss) > 1 else "")
    elif ph == "ready":
        text = f"Кинотека прокси: готов — {ENC_NAMES.get(caps['enc'], caps['enc'])}"
    elif ph == "error":
        text = "Кинотека прокси: не работает — см. «О программе»"
    else:
        text = f"Кинотека прокси: {info['note']}"
    return text if len(text) <= 127 else text[:126] + "…"


def status_text():
    ph = phase()
    now = {"stream": "идёт поток", "ready": "готов, потоков нет", "error": "не работает",
           "check": info["note"]}[ph]
    lines = [f"Сейчас: {now}"]
    if caps:
        lines.append(f"Перекодирует: {how()}")
    with lock:
        ss = list(streams.values())
    for i, s in enumerate(ss, 1):
        took = max(1.0, time.time() - s["start"])
        idle = time.monotonic() - s["last"]
        parts = s["path"].split("/")
        lines += ["", f"Поток {i}:" if len(ss) > 1 else "Поток:",
                  f"  {' / '.join(parts[-2:])}",
                  f"  с {clock(s['at'])}" + (f" · {s['what']}" if s["what"] else ""),
                  f"  отдано {size_text(s['bytes'])} за {clock(took)} ({s['bytes'] * 8 / took / 1e6:.0f} Мбит/с)".replace(".", ","),
                  "  сейчас: " + ("отдаёт" if idle < 5 else f"ждёт {clock(idle)} — у плеера запас набран или пауза")]
    lines += ["", f"С запуска ({time.strftime('%d.%m %H:%M', time.localtime(info['started']))}): потоков "
              f"{info['streams_total'] + len(ss)}, отдано {size_text(info['bytes_total'] + sum(s['bytes'] for s in ss))}",
              f"Сайт: {ARGS.server} — " + ("связь есть" if info["server_ok"] else f"нет связи ({info['server_err']})"
                                            if info["server_ok"] is False else "ещё не проверял")]
    if info["last_error"]:
        lines.append(f"Последняя ошибка: {info['last_error']}")
    return "\n".join(lines)


def about_text():
    lines = [f"Кинотека прокси, версия {VERSION}",
             "Совместимое видео для плеера сайта (H.264, HDR → SDR) делает этот компьютер, а не сервер.", "",
             f"Сайт: {ARGS.server} — " + ("связь есть" if info["server_ok"] else f"нет связи ({info['server_err']})"
                                          if info["server_ok"] is False else "ещё не проверял"),
             f"Плеер ищет прокси по сетевому адресу этого компьютера, порт {ARGS.port}.", ""]
    lines += [f"Видеокарта: {g}" for g in info["gpu"]] or ["Видеокарта: ffmpeg не видит ни одной (Vulkan)"]
    lines += [f"Адаптер: {d}" for d in info["drivers"]]
    lines += [f"ffmpeg: {info['ffmpeg'] or '—'}", f"  {ARGS.ffmpeg}", ""]
    res = info["results"]
    for kind, title, names in (("enc", "Кодер H.264", ENC_NAMES), ("pipe", "HDR → SDR", PIPE_NAMES)):
        lines.append(f"{title}:")
        for name, ok, why in res.get(kind, []):
            used = " — используется" if caps.get(kind) == name else ""
            lines.append(f"  {'✓' if ok else '✗'} {names.get(name, name)}{used}" + ("" if ok else f": {why}"))
        if not res.get(kind):
            lines.append("  ещё не проверял")
    lines.append("")
    if not caps:
        lines.append("Итог: " + ("не работает — ffmpeg не прошёл проверки (причины выше); плеер берёт видео с сервера."
                                 if info["phase"] == "error" else info["note"]))
    elif caps["enc"] == "libx264":
        lines.append("Итог: работает, но кодирует процессор — H.264 до 1080p, процессор сильно загружен. Кодер видеокарты "
                     "не нашёлся — причины выше (часто — старый драйвер).")
    elif caps["pipe"] == "cpu":
        lines.append("Итог: работает на видеокарте в исходном размере; HDR-фильмы — до 1080p (перевод HDR на процессоре).")
    else:
        lines.append(f"Итог: работает на видеокарте — H.264 в исходном размере (до 4K), HDR → SDR — "
                     f"{PIPE_NAMES.get(caps['pipe'], caps['pipe'])}.")
    lines += ["", "Ctrl+C в этом окне — скопировать текст."]
    return "\n".join(lines)


# ---------------------------------------------------------------- значок

ICON_COLORS = {"check": (138, 143, 152), "ready": (245, 166, 35), "stream": (47, 191, 113), "error": (229, 72, 77)}


def icon_bytes(rgb, sizes=(16, 20, 24, 32, 40, 48, 64)):
    """ICO: круг цвета rgb с белым треугольником «play» (сглаживание — 4×4 точки на пиксель), 32 бита с прозрачностью."""
    def inside_tri(x, y):
        (ax, ay), (bx, by), (cx, cy) = (0.40, 0.29), (0.40, 0.71), (0.73, 0.50)
        d1 = (x - bx) * (ay - by) - (ax - bx) * (y - by)
        d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
        d3 = (x - ax) * (cy - ay) - (cx - ax) * (y - ay)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

    images = []
    for n in sizes:
        rows = []
        for py in range(n - 1, -1, -1):  # BMP — снизу вверх
            row = bytearray()
            for px in range(n):
                circ = tri = 0
                for sy in range(4):
                    for sx in range(4):
                        x, y = (px + (sx + 0.5) / 4) / n, (py + (sy + 0.5) / 4) / n
                        if (x - 0.5) ** 2 + (y - 0.5) ** 2 <= 0.47 ** 2:
                            circ += 1
                            tri += inside_tri(x, y)
                a, t = circ / 16, tri / 16
                r, g, b = (round(c * (1 - t / a) + 255 * (t / a)) if a else 0 for c in rgb)
                row += bytes((b, g, r, round(a * 255)))
            rows.append(bytes(row))
        mask = bytes(((n + 31) // 32) * 4 * n)
        head = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 32, 0, 0, 0, 0, 0, 0)
        images.append((n, head + b"".join(rows) + mask))
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for n, data in images:
        out += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return out + b"".join(data for _, data in images)


def write_icons():
    """Значки — в папку icons (ready.ico — и у ярлыка в меню «Пуск»); рисуются ~1 с, поэтому заново — только у новой версии."""
    d = HOME / "icons"
    d.mkdir(exist_ok=True)
    try:
        if (d / "version").read_text() == str(VERSION):
            return d
    except OSError:
        pass
    for name, rgb in ICON_COLORS.items():
        (d / f"{name}.ico").write_bytes(icon_bytes(rgb))
    (d / "version").write_text(str(VERSION))
    return d


if os.name == "nt":
    import ctypes
    import winreg
    from ctypes import wintypes as wt

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                    ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                    ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD),
                    ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256), ("uVersion", wt.UINT),
                    ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD), ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]

    kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wt.HMODULE
    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = wt.ATOM
    user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    user32.CreateWindowExW.restype = wt.HWND
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wt.UINT
    user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.LoadImageW.restype = wt.HANDLE
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.CreatePopupMenu.restype = wt.HMENU
    user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
    user32.SetMenuDefaultItem.argtypes = [wt.HMENU, wt.UINT, wt.UINT]
    user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, ctypes.c_void_p]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.DestroyMenu.argtypes = [wt.HMENU]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
    user32.GetMessageW.restype = wt.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.UINT]
    user32.MessageBoxW.restype = ctypes.c_int
    shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = wt.BOOL
    shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
    shell32.ShellExecuteW.restype = wt.HINSTANCE

    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    RUN_NAME = "KinotekaProxy"

    kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
    kernel32.CreateMutexW.restype = wt.HANDLE
    _mutex = None

    def first_instance():
        """Второй запуск (ярлык, а прокси уже в трее): именованный мьютекс уже есть — ERROR_ALREADY_EXISTS. Мьютекс
        живёт, пока жив процесс."""
        global _mutex
        ctypes.set_last_error(0)
        _mutex = kernel32.CreateMutexW(None, False, "Local\\KinotekaProxy")
        return ctypes.get_last_error() != 183

    def message(text, title="Кинотека прокси", warn=False):
        user32.MessageBoxW(TRAY.hwnd if TRAY else None, text, title, (0x30 if warn else 0x40) | 0x10000)

    def autostart(on=None):
        """Запуск при входе в Windows (HKCU\\…\\Run): on=None — узнать, True / False — включить / выключить."""
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if on is None:
                try:
                    winreg.QueryValueEx(k, RUN_NAME)
                    return True
                except FileNotFoundError:
                    return False
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ,
                                  f'"{sys.executable}" "{Path(__file__).resolve()}" --server {ARGS.server}')
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
            return on

    class Tray:
        """Значок в трее: невидимое окно получает события значка и меню; цвет и подсказка — по состоянию (phase)."""
        WM_TRAY, WM_REFRESH = 0x8001, 0x8002  # WM_APP + 1, + 2
        MENU = [(1, "Состояние…"), (2, "О программе…"), None, (3, "Проверить видеокарту заново"), (4, "Открыть сайт"),
                (5, "Журнал"), None, (6, "Запускать при входе в Windows"), None, (9, "Выход")]

        def __init__(self, httpd):
            self.httpd, self.hwnd, self.shown = httpd, None, None

        def post_refresh(self):
            if self.hwnd:
                user32.PostMessageW(self.hwnd, self.WM_REFRESH, 0, 0)

        def run(self):
            try:
                user32.SetProcessDPIAware()  # чёткие значок и окна при масштабе 125–200 %
            except (AttributeError, OSError):
                pass
            d = write_icons()
            w, h = user32.GetSystemMetrics(49), user32.GetSystemMetrics(50)  # SM_CXSMICON, SM_CYSMICON
            self.icons = {k: user32.LoadImageW(None, str(d / f"{k}.ico"), 1, w, h, 0x10) for k in ICON_COLORS}  # LR_LOADFROMFILE
            hinst = kernel32.GetModuleHandleW(None)
            self.proc = WNDPROC(self.wndproc)  # ссылка — иначе сборщик мусора уберёт обработчик
            wc = WNDCLASSW()
            wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self.proc, hinst, "KinotekaProxyTray"
            if not user32.RegisterClassW(ctypes.byref(wc)):
                raise OSError(f"RegisterClassW: {ctypes.get_last_error()}")
            # До окна: CreateWindowExW сам вызывает wndproc (WM_NCCREATE, WM_CREATE…), а там это поле уже нужно
            self.taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")  # Проводник перезапустился
            self.hwnd = user32.CreateWindowExW(0, "KinotekaProxyTray", "Кинотека прокси", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not self.hwnd:
                raise OSError(f"CreateWindowExW: {ctypes.get_last_error()}")
            self.update(0)  # NIM_ADD
            user32.SetTimer(self.hwnd, 1, 2000, None)  # подсказка: «отдаёт» / «запас набран»
            msg = wt.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

        def update(self, how=1):
            """Значок: how 0 — добавить, 1 — обновить (только если поменялись цвет или подсказка)."""
            ph, tip = phase(), tip_text()
            if how == 1 and self.shown == (ph, tip):
                return
            self.shown = (ph, tip)
            n = NOTIFYICONDATAW()
            n.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            n.hWnd, n.uID, n.uFlags, n.uCallbackMessage = self.hwnd, 1, 0x1 | 0x2 | 0x4, self.WM_TRAY  # MESSAGE, ICON, TIP
            n.hIcon = self.icons.get(ph)
            n.szTip = tip
            shell32.Shell_NotifyIconW(how, ctypes.byref(n))

        def wndproc(self, hwnd, msg, wparam, lparam):
            try:
                if msg == self.WM_TRAY:
                    if lparam & 0xFFFF in (0x202, 0x205):  # WM_LBUTTONUP, WM_RBUTTONUP — меню
                        self.menu()
                    return 0
                if msg in (self.WM_REFRESH, 0x113):  # WM_TIMER
                    self.update()
                    return 0
                if msg == self.taskbar_created:
                    self.update(0)
                    return 0
                if msg == 0x2:  # WM_DESTROY
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:
                log("значок:", traceback.format_exc())
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        def menu(self):
            m = user32.CreatePopupMenu()
            auto = autostart()
            for item in self.MENU:
                if item is None:
                    user32.AppendMenuW(m, 0x800, 0, None)  # MF_SEPARATOR
                else:
                    flags = 0x8 if item[0] == 6 and auto else 0  # MF_CHECKED
                    flags |= 0x1 if item[0] == 3 and detecting.locked() else 0  # MF_GRAYED — уже проверяет
                    user32.AppendMenuW(m, flags, item[0], item[1])
            user32.SetMenuDefaultItem(m, 1, 0)
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)  # иначе меню не закрывается щелчком мимо
            cmd = user32.TrackPopupMenu(m, 0x2 | 0x100 | 0x80, pt.x, pt.y, 0, self.hwnd, None)  # RIGHTBUTTON, RETURNCMD, NONOTIFY
            user32.PostMessageW(self.hwnd, 0, 0, 0)
            user32.DestroyMenu(m)
            if cmd == 1:
                message(status_text(), "Кинотека прокси — состояние")
            elif cmd == 2:
                message(about_text(), "Кинотека прокси — о программе")
            elif cmd == 3:
                threading.Thread(target=detect, daemon=True).start()
            elif cmd == 4:
                shell32.ShellExecuteW(None, "open", ARGS.server, None, None, 1)
            elif cmd == 5:
                shell32.ShellExecuteW(None, "open", "notepad.exe", str(LOG_PATH), None, 1)
            elif cmd == 6:
                autostart(not auto)
            elif cmd == 9:
                self.quit()

        def quit(self):
            n = NOTIFYICONDATAW()
            n.cbSize, n.hWnd, n.uID = ctypes.sizeof(NOTIFYICONDATAW), self.hwnd, 1
            shell32.Shell_NotifyIconW(2, ctypes.byref(n))  # NIM_DELETE
            with lock:
                for p in list(runs):
                    p.kill()
            threading.Thread(target=self.httpd.shutdown, daemon=True).start()
            log("выход по меню")
            user32.DestroyWindow(self.hwnd)


def main():
    global ARGS, TRAY, LOG_PATH
    ap = argparse.ArgumentParser(description="Прокси Кинотеки: совместимое видео на видеокарте этого компьютера")
    ap.add_argument("--server", required=True, help="адрес сайта: https://kino.example.ru (или http://…)")
    ap.add_argument("--ffmpeg", default=str(HOME / "ffmpeg.exe") if os.name == "nt" else "ffmpeg")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--enc", help="кодер вместо найденного (h264_nvenc, h264_qsv, h264_amf, libx264)")
    ap.add_argument("--pipe", help="перевод HDR вместо найденного (opencl, placebo, cpu)")
    ap.add_argument("--log", default=None, help="файл журнала (pythonw — всегда в файл, рядом со скриптом)")
    ap.add_argument("--no-tray", action="store_true", help="без значка в трее (Windows)")
    ARGS = ap.parse_args()
    ARGS.server = ARGS.server.rstrip("/")
    tray = os.name == "nt" and not ARGS.no_tray
    if os.name == "nt" and not first_instance():  # до журнала: его держит открытым первый
        if tray:
            message("Прокси уже запущен — его значок в трее, возле часов (бывает спрятан под стрелкой ^); "
                    "меню — щелчком по значку.")
        return
    if ARGS.log or sys.stderr is None:  # pythonw: консоли нет
        LOG_PATH = Path(ARGS.log or LOG_PATH)
        try:
            if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1 << 20:
                LOG_PATH.replace(LOG_PATH.with_suffix(".old.log"))
        except OSError:
            pass
        sys.stderr = sys.stdout = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    try:
        httpd = Server(("0.0.0.0", ARGS.port), Handler)
    except OSError as err:  # порт занят: прежняя версия прокси (без значка) или другая программа
        log("порт занят:", err)
        if tray:
            message(f"Порт {ARGS.port} занят — прокси запустить нельзя. Скорее всего, работает прежняя версия прокси "
                    f"(без значка): вставьте настройку из админки сайта ещё раз — она её остановит. Иначе порт занят "
                    f"другой программой.", warn=True)
        return
    log(f"прокси {VERSION}: порт {ARGS.port}, сервер {ARGS.server}, ffmpeg {ARGS.ffmpeg}")
    if n := clean_leftovers():  # после порта: второй экземпляр сюда не доходит и чужого не тронет
        log(f"убрано от прошлого запуска: {n}")
    threading.Thread(target=detect, daemon=True).start()
    if not tray:
        return httpd.serve_forever()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        TRAY = Tray(httpd)
        TRAY.run()
    except Exception:
        TRAY = None
        log("значок в трее не получился — работаю без него:", traceback.format_exc())
        threading.Event().wait()
    os._exit(0)  # выход по меню: потоки HTTP — не ждать


if __name__ == "__main__":
    main()
