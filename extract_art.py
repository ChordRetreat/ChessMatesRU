#!/usr/bin/env python3
"""Извлечение графики Chess Mates с компакт-диска 1996 года.

Требуются Python 3.9+ и Pillow. Пример запуска из папки с ресурсами диска
    python3 extract_art.py RES out
Переключатель --raw дополнительно извлекает все кадры Pak, включая
отдельные слои и разностные кадры. Это не готовые видеоролики.
Сценические координаты хранятся в ресурсах Img и MuV.
"""
import argparse
import json
import struct
from functools import lru_cache
from pathlib import Path
from PIL import Image

# Координаты узлов доски в исходных 640 × 480, от левого верхнего угла.
# Получены подгонкой прямых вдоль границ чёрных и белых полей Pak 3000.
GRID = [[[59.36, 136.55], [103.78, 133.61], [147.13, 130.75], [193.17, 127.7], [236.8, 124.81], [281.21, 121.88], [328.04, 118.78], [371.6, 115.9], [413.76, 113.11]], [[65.9, 166.23], [111.51, 162.82], [156.24, 159.47], [203.32, 155.95], [248.29, 152.58], [294.1, 149.16], [341.94, 145.58], [386.93, 142.21], [430.8, 138.93]], [[73.58, 201.07], [120.56, 196.99], [166.86, 192.97], [215.12, 188.78], [261.6, 184.75], [308.97, 180.63], [357.91, 176.38], [404.48, 172.34], [450.23, 168.37]], [[81.31, 236.12], [129.67, 231.4], [177.56, 226.72], [227.02, 221.9], [275.03, 217.21], [323.99, 212.43], [374.07, 207.54], [422.24, 202.84], [469.9, 198.18]], [[89.11, 271.53], [138.85, 266.08], [188.32, 260.66], [238.95, 255.11], [288.47, 249.68], [338.97, 244.14], [390.15, 238.53], [439.86, 233.09], [489.36, 227.66]], [[97.2, 308.21], [148.38, 302.08], [199.51, 295.96], [251.4, 289.75], [302.52, 283.63], [354.67, 277.39], [407.05, 271.12], [458.43, 264.97], [509.91, 258.81]], [[106.33, 349.64], [159.07, 342.44], [211.95, 335.22], [265.13, 327.96], [317.89, 320.76], [371.69, 313.42], [425.2, 306.12], [478.19, 298.89], [531.55, 291.6]], [[115.19, 389.8], [169.49, 381.81], [224.17, 373.76], [278.71, 365.74], [333.18, 357.73], [388.76, 349.55], [443.54, 341.49], [498.31, 333.43], [553.78, 325.27]], [[125.38, 436.01], [181.37, 426.68], [237.95, 417.24], [293.87, 407.92], [350.08, 398.55], [407.39, 388.99], [463.34, 379.67], [519.76, 370.26], [577.15, 360.69]]]


@lru_cache(maxsize=6)
def records(lib):
    data = (INPUT / (lib + ".PRX")).read_bytes()
    base = data.index(b"PRS Format Resource File")
    count = struct.unpack_from(">H", data, 142)[0]
    result = {}
    for i in range(count):
        _, heap, offset, tag, rid, _, size = struct.unpack_from(
            ">H6sI4sHHI", data, 168 + 24*i)
        if heap != b"heaprc":
            continue
        p = base + offset
        if p + size > len(data):
            raise ValueError(f"{lib} {rid}: запись выходит за границы файла")
        result[tag.decode("ascii").strip(), rid] = data[p:p+size]
    return result


@lru_cache(maxsize=4)
def palette(number):
    data = records("GRAPH1")["clu", number]
    # Таблица из 256 цветов. В каждой записи номер и три 16-битные компоненты.
    return b"".join(data[p+2:p+8:2] for p in range(8, len(data), 8))


def packets(lib, rid):
    data = records(lib)["Pak", rid]
    version, count, _ = struct.unpack_from(">HHH", data)
    if version not in (2, 0x8002):
        raise ValueError(f"{lib} {rid}: неизвестный формат {version}")
    offsets = struct.unpack_from(f">{count}I", data, 6) + (len(data),)
    for begin, end in zip(offsets, offsets[1:]):
        anchor = (0, 0)
        if version & 0x8000:
            anchor = struct.unpack_from(">hh", data, begin)
            begin += 4
        width, height = struct.unpack_from(">HH", data, begin)
        yield anchor, width, height, data[begin+4:end]


def render(packet, clut=128):
    _, w, h, data = packet
    if not (0 < w <= 4096 and 0 < h <= 8192):
        raise ValueError(f"Недопустимый размер кадра {w} × {h}")
    pixel = bytearray(w*h)
    alpha = bytearray(w*h)
    loops = []
    x = y = p = 0
    while p < len(data):
        code = data[p]
        p += 1
        if code == 0x41:
            break
        if code & 0x80:
            x = 0
            y += 1
        op = (code >> 5) & 3
        n = code & 31
        if not n:
            n = struct.unpack_from(">H", data, p)[0]
            p += 2
        # 0 повторяет блок, 1 пропускает прозрачные пиксели,
        # 2 задаёт одноцветный отрезок, 3 копирует индексы палитры.
        if op == 0:
            if n == 1:
                remaining, restart = loops.pop()
                if remaining > 1:
                    loops.append((remaining - 1, restart))
                    p = restart
            else:
                loops.append((n, p))
            continue
        if x+n > w or y >= h:
            raise ValueError(f"Выход за границу кадра в позиции {p}")
        at = y*w + x
        if op == 2:
            pixel[at:at+n] = data[p:p+1] * n
            p += 1
        elif op == 3:
            pixel[at:at+n] = data[p:p+n]
            p += n
        if op != 1:
            alpha[at:at+n] = b"\xff" * n
        x += n
    else:
        raise ValueError("Нет маркера конца кадра")
    im = Image.frombytes("P", (w, h), bytes(pixel))
    im.putpalette(palette(clut))
    im = im.convert("RGBA")
    im.putalpha(Image.frombytes("L", (w, h), bytes(alpha)))
    return im


def catalog(dst):
    manifest = {}

    def emit(lib, rid, k, name, crop=False):
        packet = list(packets(lib, rid))[k]
        im = render(packet)
        bounds = im.getbbox() if crop else (0, 0, *im.size)
        if crop:
            im = im.crop(bounds)
        im.save(dst / (name + ".png"))
        manifest[name] = dict(source=lib+".PRX", pak=rid, frame=k,
                              size=im.size, bounds=bounds, origin=packet[0])

    for i, rid in enumerate((3000, 25001, 25002, 25003, 25004, 25005, 25006)):
        emit("GRAPH1", rid, 0, f"board{i}")
    emit("GRAPH1", 25000, 0, "board-parchment")
    emit("MISCMUV", 22222, 0, "wizard")
    emit("GRAPH1", 25500, 0, "gem")
    emit("GRAPH1", 25008, 0, "bubble")
    emit("GRAPH1", 3002, 0, "menu", True)
    emit("GRAPH1", 3023, 0, "progress")
    for rid, kind in [(25510, "learn"), (25520, "play"), (25530, "puzzle")]:
        emit("GRAPH1", rid, 0, "cert-"+kind)
    for i, name in enumerate(("fork", "pin", "skewer", "remove", "discovery", "double", "mate")):
        emit("GRAPH1", 24001+i*100, 0, "topic-"+name, True)
    for i, name in enumerate("bknqr"):
        emit("GRAPH1", 24800+i*10, 0, "arrows-"+name)
    # Имена графических файлов обозначают наборы. Красный 2005, серый 2007.
    for i, name in enumerate("rpbqkn"):
        for group, rid in [("w", 2005), ("b", 2007), ("back", 2006)]:
            emit("PIECES", rid, i, f"piece-{group}{name}", True)
    for i, name in enumerate("rnbqkp"):
        for group, k in [("w", i), ("b", i+6)]:
            emit("PIECES", 2300, k, f"small-{group}{name}", True)
    for i in range(6):
        emit("PIECES", 2200, i, f"puff{i}")

    # Подбор фаз речи для циклической анимации, без привязки к фонемам.
    def frames(rid):
        return list(map(render, packets("WIZARD", rid)))
    bodies, heads, eyes = frames(20900), frames(21000), frames(20800)
    phases = [(55,28),(56,28),(59,28),(61,28),(60,29),(57,29),
              (55,29),(62,29),(64,34),(59,29),(58,29),(56,28)]
    for i, (head, eye) in enumerate(phases):
        im = Image.new("RGBA", (129,214))
        im.alpha_composite(bodies[5], (0,61))
        im.alpha_composite(heads[head], (5,0))
        im.alpha_composite(eyes[eye], (30,41))
        im.save(dst / f"talk{i}.png")
        manifest[f"talk{i}"] = dict(source="WIZARD.PRX", layers=[
            [20900,5,0,61], [21000,head,5,0], [20800,eye,30,41]])

    for rid, key, n in [(20130, "cheer", 14), (21120, "surprise", 6)]:
        muv = records("MISCMUV")["MuV", rid]
        img = records("MISCMUV")["Img", rid]
        h, w = struct.unpack_from(">hh", muv, 10)
        for i, packet in enumerate(list(packets("MISCMUV", rid))[:n]):
            y, x = struct.unpack_from(">hh", img, i*12)
            im = Image.new("RGBA", (w,h))
            im.alpha_composite(render(packet), (x,y))
            im.save(dst / f"{key}{i}.png")
            manifest[f"{key}{i}"] = dict(source="MISCMUV.PRX", pak=rid, frame=i, offset=[x,y])

    for i, name in enumerate("rnbqk"):
        for side, base in [("w",0), ("b",1000)]:
            rid = base + (i+1)*100
            ims = list(map(render, packets("PIECES", rid)))
            bbox = Image.new("L", ims[0].size)
            for im in ims:
                bbox.paste(255, (0,0,*im.size), im)
            for k, im in enumerate(ims):
                key = f"turn-{side}{name}{k}"
                im.crop(bbox.getbbox()).save(dst / (key+".png"))
                manifest[key] = dict(source="PIECES.PRX", pak=rid, frame=k, bounds=bbox.getbbox())
    (dst / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (dst / "grid.json").write_text(json.dumps(GRID), encoding="utf-8")
    print(f"Готово изображений для игры: {len(manifest)}")


def raw_frames(dst):
    total = 0
    for lib in sorted(f.stem for f in INPUT.glob("*.PRX") if f.stem != "SOUND"):
        data = records(lib)
        for (tag, rid) in data:
            if tag != "Pak":
                continue
            folder = dst / lib / str(rid)
            folder.mkdir(parents=True, exist_ok=True)
            index = []
            for i, packet in enumerate(packets(lib, rid)):
                clut = (129 if rid == 3001 else 131 if rid == 3005 else 128)
                im = render(packet, clut)
                im.save(folder / f"{i:04d}.png")
                index.append(dict(frame=i, origin=packet[0], size=im.size))
                total += 1
            (folder / "frames.json").write_text(json.dumps(index), encoding="utf-8")
            for part in ("Img", "MuV", "Ply"):
                if (part, rid) in data:
                    (folder / (part+".bin")).write_bytes(data[part, rid])
    print(f"Извлечено исходных кадров: {total}")


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("RES", type=Path)
    arg.add_argument("output", type=Path)
    arg.add_argument("--raw", action="store_true")
    args = arg.parse_args()
    INPUT = args.RES
    args.output.mkdir(parents=True, exist_ok=True)
    catalog(args.output)
    if args.raw:
        raw_frames(args.output / "raw")
