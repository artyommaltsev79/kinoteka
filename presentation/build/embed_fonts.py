"""Встроить шрифты презентации в PPTX и пометить текст русским — чтобы на чужом компьютере не было «квадратиков».

python3 embed_fonts.py ../Кинотека.pptx           # переписывает файл на месте
python3 embed_fonts.py --check-eot <ttf> <fntdata> # сверить свой EOT с образцом (например, от LibreOffice)

Что делает:
1. Шрифты из ../fonts (Oranienbaum, Golos Text, Sofia Sans Extra Condensed) → EOT без сжатия (версия 0x00020002,
   как пишет LibreOffice 26.2 и читает PowerPoint) → ppt/fonts/*.fntdata, <p:embeddedFontLst> в presentation.xml,
   embedTrueTypeFonts="1". PowerPoint берёт их из файла, даже если шрифты не установлены.
2. lang="en-US" → "ru-RU" (pptxgenjs помечает весь текст английским: красные подчёркивания и подбор замены шрифта
   по западной кодировке).
3. charset="0" → "-52" (RUSSIAN_CHARSET) у шрифтов в тексте и в теме: если шрифт всё же не загрузится, PowerPoint
   подберёт замену с кириллицей, а не нарисует пустые прямоугольники.
Только стандартная библиотека.
"""
import re
import struct
import sys
import zipfile
from pathlib import Path

FONTS = Path(__file__).resolve().parent.parent / "fonts"
# typeface в PPTX → {слот: файл}; один файл в двух слотах — одна связь (так делает и LibreOffice)
EMBED = {
    "Oranienbaum": {"regular": "Oranienbaum-Regular.ttf"},
    "Golos Text": {"regular": "GolosText-Regular.ttf", "bold": "GolosText-Bold.ttf"},
    "Sofia Sans Extra Condensed": {"regular": "SofiaSansExtraCondensed-Bold.ttf",
                                   "bold": "SofiaSansExtraCondensed-Bold.ttf"},
}
CHARSET = "-52"  # RUSSIAN_CHARSET (204) как знаковый байт
REL_FONT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"


def tables(ttf):
    n = struct.unpack(">H", ttf[4:6])[0]
    return {ttf[12 + 16 * i:16 + 16 * i].decode("latin-1"): struct.unpack(">II", ttf[20 + 16 * i:28 + 16 * i])
            for i in range(n)}


def name(ttf, t, nid):
    off = t["name"][0]
    count, sto = struct.unpack(">HH", ttf[off + 2:off + 6])
    best = None
    for i in range(count):
        pid, eid, lid, n, ln, so = struct.unpack(">HHHHHH", ttf[off + 6 + 12 * i:off + 18 + 12 * i])
        if n == nid and pid == 3 and eid in (0, 1):
            raw = ttf[off + sto + so:off + sto + so + ln]
            if lid == 0x409:
                return raw
            best = best or raw
    return best or b""


def eot(ttf):
    """TTF → EOT 0x00020002 без сжатия и XOR (W3C EOT; поля заголовка — little-endian, имена — UTF-16LE).

    Заголовок — байт в байт как у LibreOffice 26.2 (vcl EOTConverter, экспорт PPTX со встроенными шрифтами).
    """
    t = tables(ttf)
    o = t["OS/2"][0]
    weight, fstype = struct.unpack(">H", ttf[o + 4:o + 6])[0], struct.unpack(">H", ttf[o + 8:o + 10])[0]
    panose = ttf[o + 32:o + 42]
    ur = struct.unpack(">IIII", ttf[o + 42:o + 58])
    fssel = struct.unpack(">H", ttf[o + 62:o + 64])[0]
    cp = struct.unpack(">II", ttf[o + 78:o + 86]) if struct.unpack(">H", ttf[o:o + 2])[0] >= 1 else (0, 0)
    csa = struct.unpack(">I", ttf[t["head"][0] + 8:t["head"][0] + 12])[0]
    le = lambda s: bytes(s[i ^ 1] for i in range(len(s)))   # UTF-16BE из таблицы name → UTF-16LE
    body = struct.pack("<10sBBIHH4I2II4I", panose, 0, fssel & 1, weight, fstype, 0x504C, *ur, *cp, csa, 0, 0, 0, 0)
    body += struct.pack("<H", 0)
    for nid in (1, 2, 5, 4):
        s = le(name(ttf, t, nid)) + b"\0\0"                 # с завершающим нулём, как у LibreOffice
        body += struct.pack("<H", len(s)) + s + struct.pack("<H", 0)
    body += struct.pack("<H", 0)                              # RootStringSize (последний Padding5 уже записан)
    # RootStringCheckSum (сумма пустой строки XOR 0x50475342), EUDCCodePage 1252, Padding6, Signature, EUDCFlags, EUDCFontSize
    body += struct.pack("<IIHHII", 0x50475342, 1252, 0, 0, 0, 0)
    head = struct.pack("<IIII", 16 + len(body) + len(ttf), len(ttf), 0x00020002, 0)
    return head + body + ttf


def pitch(ttf):
    t = tables(ttf)
    serif = ttf[t["OS/2"][0] + 32] == 2 and ttf[t["OS/2"][0] + 33] not in (11, 12, 13, 14, 15)  # латинский текст, засечки
    return ("18" if serif else "34"), ttf[t["OS/2"][0] + 32:t["OS/2"][0] + 42].hex().upper()


def embed(path):
    path = Path(path)
    zin = zipfile.ZipFile(path)
    files = {n: zin.read(n) for n in zin.namelist()}
    order = zin.namelist()
    zin.close()

    # 2–3. язык и кодировка шрифтов
    for n in list(files):
        if re.match(r"ppt/(slides|slideLayouts|slideMasters|notesSlides|notesMasters|theme)/[^/]+\.xml$", n) \
                or n == "ppt/presentation.xml":
            x = files[n].decode("utf-8")
            x = x.replace('lang="en-US"', 'lang="ru-RU"').replace('altLang="en-US"', 'altLang="ru-RU"')
            x = re.sub(r'(<a:(?:latin|ea|cs)\b[^>]*?)\scharset="0"', rf'\1 charset="{CHARSET}"', x)
            if n.startswith("ppt/theme/"):  # шрифты темы: <a:latin typeface="Oranienbaum"/> → с кодировкой
                x = re.sub(r'<a:latin typeface="([^"]+)"\s*/>',
                           lambda m: f'<a:latin typeface="{m.group(1)}" charset="{CHARSET}"/>' if m.group(1) else m.group(0), x)
            files[n] = x.encode("utf-8")

    # 1. шрифты
    pres = files["ppt/presentation.xml"].decode("utf-8")
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    if "<p:embeddedFontLst>" in pres:
        sys.exit("шрифты уже встроены")
    used = [int(x) for x in re.findall(r'Id="rId(\d+)"', rels)]
    rid = max(used) + 1
    by_file, entries = {}, []
    for face, slots in EMBED.items():
        parts = []
        for slot, fname in slots.items():
            if fname not in by_file:
                ttf = (FONTS / fname).read_bytes()
                part = f"fonts/font{len(by_file) + 1}.fntdata"
                files["ppt/" + part] = eot(ttf)
                order.append("ppt/" + part)
                rels = rels.replace("</Relationships>",
                                    f'<Relationship Id="rId{rid}" Type="{REL_FONT}" Target="{part}"/></Relationships>')
                by_file[fname] = f"rId{rid}"
                rid += 1
            parts.append(f'<p:{slot} r:id="{by_file[fname]}"/>')
        pf, panose = pitch((FONTS / next(iter(slots.values()))).read_bytes())
        entries.append(f'<p:embeddedFont><p:font typeface="{face}" panose="{panose}" pitchFamily="{pf}" '
                       f'charset="{CHARSET}"/>{"".join(parts)}</p:embeddedFont>')
    lst = "<p:embeddedFontLst>" + "".join(entries) + "</p:embeddedFontLst>"
    # порядок детей <p:presentation>: … sldSz, notesSz, smartTags, embeddedFontLst, custShowLst, … defaultTextStyle
    m = re.search(r"<p:notesSz[^>]*/>", pres)
    pres = pres[:m.end()] + lst + pres[m.end():]
    pres = re.sub(r"<p:presentation\b", '<p:presentation embedTrueTypeFonts="1"', pres, count=1)
    files["ppt/presentation.xml"] = pres.encode("utf-8")
    files["ppt/_rels/presentation.xml.rels"] = rels.encode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    if 'Extension="fntdata"' not in ct:
        ct = ct.replace("<Default ", '<Default Extension="fntdata" ContentType="application/x-fontdata"/><Default ', 1)
    files["[Content_Types].xml"] = ct.encode("utf-8")

    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in order:
            z.writestr(n, files[n])
    tmp.replace(path)
    print(f"{path.name}: встроено {len(by_file)} файлов шрифтов, {len(EMBED)} семейства")


if __name__ == "__main__":
    if sys.argv[1] == "--check-eot":
        mine, ref = eot(Path(sys.argv[2]).read_bytes()), Path(sys.argv[3]).read_bytes()
        diff = [i for i in range(min(len(mine), len(ref))) if mine[i] != ref[i]][:10]
        print("совпадает" if mine == ref else f"отличается: длины {len(mine)} / {len(ref)}, байты {diff}")
    else:
        embed(sys.argv[1])
