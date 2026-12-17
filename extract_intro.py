#!/usr/bin/env python3
"""Извлечение сцен вступления Chess Mates (1996) из архивов оригинальной игры.

Зависимости: Python 3.9+, Pillow и соседние файлы extract_art.py
и extract_intro_speech.py.
Запуск из корня проекта:
    python3 Archive/Tools/extract_intro.py Archive/Original GameData/Intro

Входные архивы: INTRO1.PRX (сцены), WIZARD.PRX (речь), GRAPH1.PRX (палитра).
Для повторного получения двенадцати обычных фаз речи с жезлом можно передать
параметр --talk GameData/Art.
"""
import argparse
import struct
from functools import lru_cache
from pathlib import Path
from PIL import Image
import extract_art as art
from extract_intro_speech import line_frames

STAGE = (640, 480)
RATE = 10
PHASES = ((55, 28), (56, 28), (59, 28), (61, 28), (60, 29), (57, 29),
          (55, 29), (62, 29), (64, 34), (59, 29), (58, 29), (56, 28))


@lru_cache(maxsize=None)
def track(rid):
    resources = art.records("INTRO1")
    # MuV задаёт начало локальной системы координат и единицу времени.
    y, x, _, _, h, w, duration, timescale = struct.unpack_from(
        ">6hIH", resources["MuV", rid], 2)
    offsets = tuple(struct.iter_unpack(">6h", resources["Img", rid]))
    events = tuple(struct.iter_unpack(">HHIIhh", resources["Ply", rid]))
    sprites = tuple(map(art.render, art.packets("INTRO1", rid)))
    if timescale != 600 or duration % (timescale // RATE):
        raise ValueError(f"Неизвестный шаг времени для MuV {rid}")
    return x, y, duration // (timescale // RATE), offsets, events, sprites


def composite(canvas, rid, frame):
    x, y, _, offsets, events, sprites = track(rid)
    tick = frame * 60
    # Несколько записей Ply могут быть активны одновременно. Для каждой
    # используются смещение кадра Img и дополнительный сдвиг в Ply.
    for op, index, begin, length, dx, dy in events:
        if op in (0x0200, 0x0A00) or not begin <= tick < begin+length:
            continue
        if op not in (0x0300, 0x0400, 0x0500, 0x0600):
            raise ValueError(f"Неизвестная команда {op:#x} в Ply {rid}")
        oy, ox, _, _, h, w = offsets[index]
        sprite = sprites[index]
        if sprite.size != (w, h):
            raise ValueError(f"Разные размеры Img и Pak {rid} кадр {index}")
        canvas.alpha_composite(sprite, (x + ox + dx, y + oy + dy))


def speaking_frames(body):
    bodies, heads, eyes = [tuple(map(art.render, art.packets("WIZARD", rid)))
                          for rid in (20900, 21000, 20800)]
    for head, eye in PHASES:
        frame = Image.new("RGBA", (129, 214))
        frame.alpha_composite(bodies[body], (0, 214 - bodies[body].height))
        frame.alpha_composite(heads[head], (5, 0))
        frame.alpha_composite(eyes[eye], (30, 41))
        yield frame


def export(dst, talk):
    dst.mkdir(parents=True, exist_ok=True)
    raised_hands = tuple(line_frames(13))[-1]
    full = tuple(speaking_frames(5))
    if talk:
        talk.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(full):
            frame.save(talk / f"talk{i}.png")
    for i, frame in enumerate(speaking_frames(2)):
        frame.save(dst / f"nowand{i}.png")

    # Отдельные слои для пауз между сценами.
    for name, rid, idx in (("banner", 22002, track(22002)[2] - 1),
                           ("wand", 23130, 0), ("carpet", 22100, 7)):
        layer = Image.new("RGBA", STAGE)
        composite(layer, rid, idx)
        layer.save(dst / f"{name}.png")

    # Порядок запуска параллельных дорожек задан первым сценарием игры.
    for name, rid in (("fly", 22000), ("dust", 22001), ("puff", 25200),
                      ("wanda", 23017), ("back", 23019), ("carpet", 22600),
                      ("rug", 22004)):
        count = track(rid)[2]
        for i in range(count):
            frame = Image.new("RGBA", STAGE)
            if name == "dust":
                # Знамя появляется на 100 мс позже взмаха волшебника.
                composite(frame, 22002, min(i - 1, track(22002)[2] - 1))
            elif name == "puff":
                # На пике вспышки убираем знамя, оставляем Вигби.
                if i < 2:
                    composite(frame, 22002, track(22002)[2] - 1)
                frame.alpha_composite(raised_hands, (480, 0))
            elif name == "rug":
                # Регби и Вигби двигаются независимо, старт одновременный.
                composite(frame, 22100, i)
            composite(frame, rid, i)
            frame.save(dst / f"{name}{i}.png")
        print(f"{name}  {count} кадров  {count / RATE:.1f} с")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("RES", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--talk", type=Path)
    args = parser.parse_args()
    art.INPUT = args.RES
    export(args.output, args.talk)
