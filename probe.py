#!/usr/bin/env python3
"""Длительность и языки дорожек видео на шаре — для разбора одноимённых фильмов (см. CLAUDE.md).

    .venv/bin/python probe.py "Video/Godzilla (Годзилла) HDTV.avi" "Movie/Some Disc Folder"

Путь — как ключ в overrides.json: <источник>/<путь от корня шары>. Читается только начало файла.
"""

import json
import os
import struct
import sys
from pathlib import Path

import smbclient

ROOT = Path(__file__).resolve().parent
VAR_DIR = Path(os.environ.get("KINOTEKA_DATA") or ROOT)  # где config.json — как в movie_db.py


def mkv_info(data):
    info = max(data.find(b"\x15\x49\xa9\x66"), 0)  # Segment Info: Duration ищем после него, а не во вложениях
    scale = 1_000_000
    i = data.find(b"\x2a\xd7\xb1", info)  # TimecodeScale
    if i >= 0 and data[i + 3] & 0x80:
        n = data[i + 3] & 0x7f
        scale = int.from_bytes(data[i + 4:i + 4 + n], "big")
    minutes = None
    for size, fmt in ((0x88, ">d"), (0x84, ">f")):  # Duration (float 8 или 4 байта)
        j = data.find(b"\x44\x89" + bytes([size]), info)
        if j >= 0:
            value = struct.unpack(fmt, data[j + 3:j + 3 + (size & 0x7f)])[0] * scale / 1e9 / 60
            if 0 < value < 1000:
                minutes = value
                break
    langs, pos = [], 0
    while (pos := data.find(b"\x22\xb5\x9c", pos)) >= 0:  # Language дорожки
        n = data[pos + 3] & 0x7f
        code = data[pos + 4:pos + 4 + n].decode("ascii", "replace").strip("\x00")
        if code.isalpha() and len(code) == 3:
            langs.append(code)
        pos += 4
    return minutes, langs


def avi_minutes(data):
    i = data.find(b"avih")
    us_per_frame, frames = struct.unpack("<I12xI", data[i + 8:i + 8 + 20])
    j = data.find(b"dmlh")  # OpenDML (>1 ГБ): полное число кадров здесь
    if j >= 0:
        frames = struct.unpack("<I", data[j + 8:j + 12])[0]
    return frames * us_per_frame / 1e6 / 60


def mpls_minutes(data):
    """Длительность плейлиста; 0 — «петля» (один клип по многу раз: меню, защита от копирования — не фильм)."""
    pl = struct.unpack(">I", data[8:12])[0]
    n_items = struct.unpack(">H", data[pl + 6:pl + 8])[0]
    pos, total, clips = pl + 10, 0, []
    for _ in range(n_items):
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        clips.append(data[pos + 2:pos + 7])
        t_in, t_out = struct.unpack(">II", data[pos + 14:pos + 22])
        total += (t_out - t_in) / 45000
        pos += 2 + length
    return 0 if len(clips) > 2 * len(set(clips)) else total / 60


def probe(unc):
    if smbclient.path.isdir(unc):  # Blu-ray: самый длинный плейлист = фильм
        best = 0
        for e in smbclient.scandir(unc + r"\BDMV\PLAYLIST"):
            with smbclient.open_file(unc + r"\BDMV\PLAYLIST" + "\\" + e.name, mode="rb", share_access="r") as fh:
                try:
                    best = max(best, mpls_minutes(fh.read()))
                except (struct.error, IndexError):
                    pass
        return best, []
    with smbclient.open_file(unc, mode="rb", share_access="r") as fh:
        data = fh.read(4 << 20)
    if data[:4] == b"RIFF":
        return avi_minutes(data), []
    return mkv_info(data)


def main():
    cfg = json.loads((VAR_DIR / "config.json").read_text(encoding="utf-8"))
    smbclient.register_session(cfg["server"], username=cfg["username"], password=cfg["password"])
    for key in sys.argv[1:]:
        unc = f"\\\\{cfg['server']}\\" + key.replace("/", "\\")
        try:
            minutes, langs = probe(unc)
            shown = f"{minutes:6.1f} мин" if minutes else "     ? мин"
            print(f"{shown}  {','.join(langs) or '-':20}  {key}")
        except Exception as e:  # noqa: BLE001 — утилита для ручной проверки, печатаем и идём дальше
            print(f"  ERR {type(e).__name__}: {e}  {key}")


if __name__ == "__main__":
    main()
