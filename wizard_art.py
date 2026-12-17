#!/usr/bin/env python3
"""Две реакции Ванды. Требуются Pillow и соседний файл extract_art.py.
Запуск из корня проекта
    python3 Archive/Tools/wizard_art.py Archive/Original GameData/Reactions
"""
import argparse
import struct
from pathlib import Path
from PIL import Image
import extract_art as source


def reactions(dst, rid, key, crop):
    lib = "KINGLRN"
    data = source.records(lib)
    h, w = struct.unpack_from(">hh", data["MuV", rid], 10)
    images = [source.render(p) for p in source.packets(lib, rid)]
    coords = [(x, y) for y, x, _, _, _, _ in
              struct.iter_unpack(">hhhhhh", data["Img", rid])]
    events = list(struct.iter_unpack(">HHIIhh", data["Ply", rid]))
    # MuV задаёт время в 600 тиках на секунду. В этих двух фильмах
    # команда 3/5 закрепляет слой на несколько кадров, 4/6 задаёт фазу.
    end = next(t for op, _, t, _, _, _ in events if op == 0xA00)
    for t in range(0, end, 60):
        frame = Image.new("RGBA", (w, h))
        for op, i, start, duration, dx, dy in events:
            if not start <= t < start + duration:
                continue
            if op in (0x300, 0x500):
                x, y = dx, dy
            elif op in (0x400, 0x600):
                x, y = coords[i]
            else:
                raise ValueError(f"{rid} / {op}")
            frame.alpha_composite(images[i], (x, y))
        # У 23012 левее сцены находится лишь одна служебная точка.
        frame.crop(crop).save(dst / f"{key}{t//60}.png")


def generate(dst):
    dst.mkdir(parents=True, exist_ok=True)
    reactions(dst, 23018, "dance", (0, 0, 129, 218))
    reactions(dst, 23012, "whisper", (111, 0, 247, 228))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source.INPUT = args.source
    generate(args.output)
