#!/usr/bin/env python3
"""Восстановление мимики Вигби из записей Gmf в начале игры Chess Mates.

Запуск из корня проекта с Python 3.9+, Pillow и соседним extract_art.py
    python3 Archive/Tools/extract_intro_speech.py Archive/Original GameData/Intro

Анимации используют координаты (480, 0) на исходном экране 640 × 480.
Длительность исходного кадра равна 0,1 с. Порядок кадров сохраняется при
растяжении по длительности переведённой реплики.
"""
import argparse
from functools import lru_cache
from pathlib import Path
import struct
from PIL import Image
import extract_art as art

LINES = (10, 13, 20, 32340, 32350, 30, 30450, 40, 50, 60)
CROP = (480, 0, 640, 244)


@lru_cache(maxsize=None)
def sprites(rid):
    resources = art.records("WIZARD")
    y, x = struct.unpack_from(">hh", resources["MuV", rid], 2)
    offsets = tuple(struct.iter_unpack(">6h", resources["Img", rid]))
    result = []
    for i, packet in enumerate(art.packets("WIZARD", rid)):
        dy, dx, _, _, h, w = offsets[i]
        sprite = art.render(packet)
        if sprite.size != (w, h):
            raise ValueError(f"Разные размеры Img и Pak {rid} кадр {i}")
        # В редакторе игры тело Вигби привязано к (151, 269).
        # На доске нижний левый угол ковра попадает в (510, 240).
        result.append((sprite, x + dx + 359 - CROP[0], y + dy - 29 - CROP[1]))
    return result


def line_frames(line):
    lib = art.records("INTRO1")
    group = lib["Gmf", line]
    count, = struct.unpack_from(">H", group, 2)
    layers = []
    length = 0
    for part in struct.unpack_from(f">{count}H", group, 12):
        # MuV в сцене указывает на внешние Pak и Img в WIZARD.PRX.
        movie = lib["MuV", part]
        pak, img = struct.unpack_from(">HH", movie, 50)
        if pak != img:
            raise ValueError(f"Разные номера Pak и Img у сцены {part}")
        # Последние 4 байта Ply у сцен внешней библиотеки здесь не
        # являются координатами персонажа. Положение берётся из WIZARD.
        events = tuple(struct.iter_unpack(">HHII4x", lib["Ply", part]))
        if events[-1][0] != 0x0A00:
            raise ValueError(f"Нет маркера конца сцены {part}")
        layers.append((sprites(pak), events[:-1]))
        length = max(length, events[-1][2])
    for t in range(0, length, 60):
        dest = Image.new("RGBA", (CROP[2] - CROP[0], CROP[3] - CROP[1]))
        for frames, events in layers:
            for op, idx, start, duration in events:
                if op == 0x0400 and start <= t < start + duration:
                    frame, x, y = frames[idx]
                    if x < 0 or y < 0 or x + frame.width > dest.width or y + frame.height > dest.height:
                        raise ValueError(f"Выход за границы кадра у сцены {line}")
                    dest.alpha_composite(frame, (x, y))
        yield dest


def export(dst):
    dst.mkdir(parents=True, exist_ok=True)
    for line in LINES:
        frames = tuple(line_frames(line))
        for index, frame in enumerate(frames):
            frame.save(dst / f"s{line}-{index}.png")
        print(f"{line}  {len(frames)} кадров")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("RES", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    art.INPUT = args.RES
    export(args.output)
