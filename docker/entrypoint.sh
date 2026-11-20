#!/bin/sh
# Запуск в контейнере: папка данных — пользователю PUID:PGID (по умолчанию 1000:1000, обычно это первый пользователь
# хоста — файлы в ./kinoteka-data будут его), сайт — от него, а не от root. Запуск с --user — как есть.
set -e
if [ "$(id -u)" = 0 ]; then
  PUID=${PUID:-1000} PGID=${PGID:-1000}
  mkdir -p "$KINOTEKA_DATA"
  [ "$(stat -c %u:%g "$KINOTEKA_DATA")" = "$PUID:$PGID" ] || chown -R "$PUID:$PGID" "$KINOTEKA_DATA"
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups "$@"
fi
exec "$@"
