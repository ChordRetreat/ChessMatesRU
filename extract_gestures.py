#!/usr/bin/env python3
"""Извлечение жестов и мимики Вигби из всех библиотек Chess Mates.

Запуск из корня проекта с Python 3.9+, Pillow и соседними модулями
extract_art.py и extract_intro_speech.py
    python3 Archive/Tools/extract_gestures.py Archive/Original GameData/Gestures

В wizard.json каждой реплике соответствует список номеров изображений.
Кадр 8 хранится в w8.png. Скорость оригинала равна 10 кадрам в секунду.
"""
import argparse
from pathlib import Path
import struct
import json
from PIL import Image
import extract_art as art
from extract_intro_speech import CROP, sprites

LAYERS = (20900, 21000, 20800)


def lines(lib):
    resources = art.records(lib)
    for (tag, number), group in sorted(resources.items()):
        if tag != "Gmf" or struct.unpack_from(">H", group, 2)[0] != 3:
            continue
        tracks = struct.unpack_from(">3H", group, 12)
        if any(("MuV", i) not in resources for i in tracks):
            continue
        layers = tuple(struct.unpack_from(">H", resources["MuV", i], 50)[0]
                       for i in tracks)
        if layers != LAYERS:
            continue
        timeline = []
        for i in tracks:
            events = tuple(struct.iter_unpack(">HHII4x", resources["Ply", i]))
            if events[-1][0] != 0x0A00:
                raise ValueError(f"{lib} {i} без завершающего маркера")
            poses = [None] * (events[-1][2] // 60)
            for op, idx, t, dt in events[:-1]:
                if op != 0x0400 or t % 60 or dt % 60:
                    raise ValueError(f"Неизвестный шаг времени в {lib} {i}")
                poses[t//60:(t+dt)//60] = [idx] * (dt//60)
            timeline.append(poses)
        # Две реплики (1740 и 5620) содержат статические или укороченные
        # слои. Удерживаем последнюю позу до конца длинной дорожки.
        length = max(map(len, timeline))
        for layer in timeline:
            layer.extend([layer[-1]] * (length - len(layer)))
        yield number, tuple(zip(*timeline))


def draw(pose):
    image = Image.new("RGBA", (CROP[2] - CROP[0], CROP[3] - CROP[1]))
    for rid, index in zip(LAYERS, pose):
        if index is None:
            continue
        sprite, x, y = sprites(rid)[index]
        # Заглушка для пустого слоя расположена за краем холста.
        if sprite.size == (1, 1) and x >= image.width and y >= image.height:
            continue
        if x < 0 or y < 0 or x + sprite.width > image.width or y + sprite.height > image.height:
            raise ValueError(f"Выход за границы кадра {rid} {index}")
        image.alpha_composite(sprite, (x, y))
    return image


def export(dst):
    dst.mkdir(parents=True, exist_ok=True)
    by_number = {}
    for path in sorted(art.INPUT.glob("*.PRX")):
        name = path.stem
        if name == "SOUND":
            continue
        for line, poses in lines(name):
            if line in by_number and by_number[line] != poses:
                raise ValueError(f"Разные анимации для {line} в {name}")
            by_number[line] = poses
    # Один и тот же кадр встречается во многих сценах. Сохраняем его один раз.
    manifest, indices = {}, {}
    for line, poses in sorted(by_number.items()):
        frames = []
        for pose in poses:
            if pose not in indices:
                index = len(indices)
                indices[pose] = index
                draw(pose).save(dst / f"w{index}.png")
            frames.append(indices[pose])
        manifest[str(line)] = frames
    (dst / "wizard.json").write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
    print(f"{len(manifest)} реплик, {len(indices)} изображений, "
          f"{sum(map(len, manifest.values()))} кадров")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("RES", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    art.INPUT = args.RES
    export(args.output)
