# Кинотека в контейнере: сайт, сканер и ffmpeg для встроенного плеера. Код — в образе (/app), настройки и данные —
# в томе /data. Запуск — docker compose up -d (docker-compose.yml), потом http://<адрес сервера>:8080 → мастер настройки.
FROM python:3.14-slim-trixie
LABEL org.opencontainers.image.title="Кинотека" \
      org.opencontainers.image.description="Домашний кинозал из сетевой папки: каталог с Кинопоиска и плеер в браузере" \
      org.opencontainers.image.source="https://github.com/artyommaltsev79/kinoteka" \
      org.opencontainers.image.licenses="MIT"

# ffmpeg — перекодирование для встроенного плеера; tzdata — часовой пояс из переменной TZ
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir smbprotocol==1.17.0

WORKDIR /app
COPY server.py movie_db.py probe.py LICENSE ./
COPY web ./web
COPY docker/entrypoint.sh /usr/local/bin/kinoteka-entrypoint

ENV KINOTEKA_DATA=/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 8080
# Порт — из config.json (web_port), если его меняли
HEALTHCHECK --interval=1m --timeout=5s --start-period=30s \
  CMD python -c "import json, urllib.request as u; p = json.load(open('/data/config.json')).get('web_port', 8080); u.urlopen(f'http://127.0.0.1:{p}/api/me', timeout=4)"
ENTRYPOINT ["kinoteka-entrypoint"]
CMD ["python", "server.py"]
