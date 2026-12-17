#!/usr/bin/env python3
"""Шесть векторных силуэтов, две палитры. Требуется Pillow.
python3 flat_art.py Flat --preview board.png
Соглашение имён в GameData/Art: b — серые, w — красные.
"""
import argparse
from math import sin, cos, pi
from pathlib import Path
import re
from PIL import Image, ImageChops, ImageDraw

SIZE = 160
SS = 4
RIM = "#fff2c8"
GLINT = "#fff5d9"
PALETTES = {
    # stroke, face, shade, reflection
    "b": ("#24212d", "#b7bac2", "#797d90", "#ece9df"),
    "w": ("#45141e", "#eb3127", "#ae1520", "#ff8a61"),
}


def coords(points):
    return [(round(x * SS), round(y * SS)) for x, y in points]


def curve(path):
    """Absolute SVG M/L/Q/C/Z segments flattened at supersampled resolution."""
    tokens = iter(re.findall(r"[MLQCZ]|-?[0-9]+(?:\.[0-9]+)?", path))
    def xy():
        return float(next(tokens)), float(next(tokens))
    vertices = []
    for op in tokens:
        if op == "Z":
            vertices.append(vertices[0])
        elif op in ("M", "L"):
            vertices.append(xy())
        else:
            assert op in ("Q", "C")
            controls = [vertices[-1], xy(), xy()]
            if op == "C":
                controls.append(xy())
            for i in range(1, 25):
                t = i / 24
                v = controls
                while len(v) > 1:
                    v = [(x + (u - x)*t, y + (w - y)*t)
                         for (x, y), (u, w) in zip(v, v[1:])]
                vertices.append(v[0])
    return vertices


class Piece:
    def __init__(self, team):
        self.ink, self.body, self.shade, self.light = PALETTES[team]
        self.image = Image.new("RGBA", (SIZE*SS, SIZE*SS))
        self.draw = ImageDraw.Draw(self.image)

    def disc(self, x, y, radius, fill, width=0):
        r = radius * SS
        xx, yy = x * SS, y * SS
        def dot(d, color):
            self.draw.ellipse((xx-d, yy-d, xx+d, yy+d), fill=color)
        if width:
            dot(r + width*SS/2, self.ink)
            r -= width*SS/2
        dot(r, fill)

    def path(self, shape, fill=None, width=0, pen=None):
        pts = curve(shape)
        if fill:
            self.draw.polygon(coords(pts), fill=fill)
        if width:
            stroke = pen or self.ink
            self.draw.line(coords(pts), fill=stroke, width=round(SS*width), joint="curve")
            for x, y in (pts[0], pts[-1]):
                self.disc(x, y, width/2, stroke)

    def band(self, x, y, span, height, width=5):
        a, b = x-span, x+span
        r = height / 2
        self.path(f"M {a} {y} L {b} {y} Q {b+2*r} {y} {b+2*r} {y+r} "
                  f"Q {b+2*r} {y+height} {b} {y+height} L {a} {y+height} "
                  f"Q {a-2*r} {y+height} {a-2*r} {y+r} Q {a-2*r} {y} {a} {y} Z",
                  self.body, width)
        self.path(f"M {a} {y+4} L {x-5} {y+4}", width=3, pen=self.light)

    def base(self, half=53):
        a, b = 80-half, 80+half
        self.path(f"M {a} 141 Q {a-2} 138 {a+2} 132 L {a+10} 121 "
                  f"Q {a+12} 118 {a+18} 118 L {b-18} 118 "
                  f"Q {b-12} 118 {b-10} 121 L {b-2} 132 Q {b+2} 138 {b} 141 "
                  f"Q {b-1} 144 {b-5} 144 L {a+5} 144 Q {a+1} 144 {a} 141 Z",
                  self.body, 6)
        self.path(f"M {a+5} 139 L {a+8} 134 L {b-18} 134 L {b-24} 122 "
                  f"L {b-14} 122 L {b-4} 136 L {b-4} 140 L {a+5} 140 Z", self.shade)
        self.path(f"M {a+12} 129 L {a+15} 125 L 68 125", width=4, pen=self.light)

    def pawn(self):
        self.path("M 48 120 C 48 107 65 100 65 79 L 95 79 C 95 100 112 107 112 120 Z",
                  self.body, 6)
        self.path("M 81 83 L 92 83 Q 93 98 105 113 L 93 113 Q 83 101 81 83 Z", self.shade)
        self.path("M 62 108 Q 69 100 71 91", width=5, pen=self.light)
        self.disc(80, 54, 29, self.body, 6)
        self.path("M 98 37 C 111 53 103 80 80 80 Q 68 79 63 72 C 85 77 103 59 98 37 Z",
                  self.shade)
        self.path("M 64 51 Q 65 41 77 38", width=6, pen=GLINT)
        self.band(80, 74, 14, 11)
        self.base(45)

    def rook(self):
        self.path("M 42 119 Q 55 95 52 59 L 108 59 Q 105 95 118 119 Z", self.body, 6)
        self.path("M 92 63 L 105 63 Q 103 94 112 115 L 99 115 Q 91 96 92 63 Z", self.shade)
        self.path("M 59 104 Q 63 88 63 74", width=6, pen=self.light)
        self.path("M 30 25 L 53 25 L 53 42 L 68 42 L 68 25 L 92 25 L 92 42 "
                  "L 107 42 L 107 25 L 130 25 L 130 55 L 114 68 L 46 68 L 30 55 Z",
                  self.body, 6)
        self.path("M 116 29 L 127 29 L 127 53 L 112 64 L 47 64 L 41 58 L 108 58 L 116 52 Z",
                  self.shade)
        self.path("M 39 48 L 39 33 L 46 33", width=4, pen=GLINT)
        self.path("M 75 33 L 84 33", width=4, pen=self.light)
        self.path("M 46 68 L 114 68", width=5)
        self.path("M 75 97 L 75 86 C 75 78 85 78 85 86 L 85 97 Z", self.ink)
        self.base(56)

    def bishop(self):
        self.path("M 43 120 C 46 109 62 100 62 85 L 98 85 C 98 100 114 109 117 120 Z",
                  self.body, 6)
        self.path("M 79 88 L 95 88 Q 96 103 109 114 L 93 114 Q 83 103 79 88 Z", self.shade)
        self.path("M 61 111 Q 68 105 70 98", width=4, pen=self.light)
        self.disc(80, 21, 10, self.body, 5)
        self.disc(77, 18, 3, GLINT)
        self.path("M 80 30 C 61 42 45 58 45 72 C 45 83 59 90 80 90 "
                  "C 101 90 115 83 115 72 C 115 58 99 42 80 30 Z", self.body, 6)
        self.path("M 102 55 C 119 74 109 85 80 85 L 61 83 Q 102 81 102 55 Z", self.shade)
        self.path("M 56 70 Q 58 58 74 47", width=5, pen=self.light)
        self.path("M 102 47 L 79 69", width=8)
        self.band(80, 85, 19, 10)
        self.base(54)

    def king(self):
        self.path("M 73 12 L 87 12 L 87 25 L 101 25 L 101 38 L 87 38 L 87 57 "
                  "L 73 57 L 73 38 L 59 38 L 59 25 L 73 25 Z", self.body, 6)
        self.path("M 79 18 L 79 30 L 66 30", width=3, pen=self.light)
        self.path("M 45 118 C 54 109 57 98 51 86 C 44 76 29 75 30 59 "
                  "C 31 43 55 40 80 57 C 105 40 129 43 130 59 "
                  "C 131 75 116 76 109 86 C 103 98 106 109 115 118 Z", self.body, 6)
        self.path("M 111 49 C 125 50 131 62 119 72 Q 102 85 100 98 L 108 115 "
                  "L 91 115 L 90 92 Q 113 69 111 49 Z", self.shade)
        self.path("M 42 62 Q 42 52 59 57", width=5, pen=GLINT)
        self.path("M 80 57 Q 90 68 80 84 Q 70 68 80 57 Z", self.ink)
        self.band(80, 87, 23, 11)
        self.path("M 64 109 L 65 105", width=5, pen=self.light)
        self.base(57)

    def queen(self):
        self.path("M 43 119 Q 60 105 49 81 L 111 81 Q 100 105 117 119 Z", self.body, 6)
        self.path("M 94 93 L 104 93 Q 103 106 110 114 L 95 114 Z", self.shade)
        self.path("M 63 111 L 65 101", width=5, pen=self.light)
        self.path("M 23 43 L 52 65 L 47 30 L 70 58 L 80 20 L 90 58 L 113 30 "
                  "L 108 65 L 137 43 L 111 94 L 49 94 Z", self.body, 6)
        self.path("M 125 57 L 106 90 L 54 90 L 49 81 L 102 81 Z", self.shade)
        self.path("M 40 64 L 48 75", width=4, pen=self.light)
        for x,y in [(22,42),(47,29),(80,18),(113,29),(138,42)]:
            self.disc(x,y,7.8,self.body,5)
            self.disc(x-1.6,y-2,2.4,GLINT)
        self.path("M 80 60 L 88 71 L 80 81 L 72 71 Z", self.ink)
        self.band(80,85,24,11)
        self.base(57)

    def knight(self):
        self.path("M 46 121 C 45 102 64 96 67 78 L 60 81 L 41 91 "
                  "Q 36 94 27 87 L 20 80 Q 15 75 20 68 L 45 40 "
                  "Q 43 32 40 22 Q 56 21 65 31 L 80 14 L 86 31 "
                  "C 109 34 134 54 138 88 L 128 84 Q 136 101 130 118 Z",
                  self.body, 6)
        self.path("M 86 35 Q 117 41 133 81 L 121 77 Q 132 95 127 115 "
                  "L 99 115 C 107 91 107 61 86 35 Z", self.shade)
        self.path("M 86 35 C 109 57 111 85 103 113", width=5)
        self.path("M 68 78 Q 82 73 84 61 C 85 78 69 86 64 93 Z", self.ink)
        self.path("M 54 109 Q 62 99 70 94", width=5, pen=self.light)
        self.path("M 30 69 L 46 51", width=5, pen=self.light)
        self.path("M 52 45 L 63 42 L 57 51 Z", self.ink, 3)
        self.disc(31, 76, 3.7, self.ink)
        self.path("M 37 89 L 49 78", width=4)
        self.path("M 70 37 L 78 26 L 81 40 Z", self.shade)
        self.path("M 106 53 Q 118 64 119 70", width=3, pen=self.light)
        self.base(55)

    def finish(self):
        alpha = self.image.getchannel("A")
        rim = alpha.copy()
        for i in range(48):
            a = 2*pi*i/48
            rim = ImageChops.lighter(rim, ImageChops.offset(
                alpha, round(SS*2.7*cos(a)), round(SS*2.7*sin(a))))
        canvas = Image.new("RGBA", self.image.size, RIM)
        canvas.putalpha(rim)
        canvas.alpha_composite(self.image)
        return canvas.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def generate(dest):
    dest.mkdir(exist_ok=True, parents=True)
    for team in PALETTES:
        for code, name in zip("kqrbnp", ("king", "queen", "rook", "bishop", "knight", "pawn")):
            figure = Piece(team)
            getattr(figure, name)()
            figure.finish().save(dest / f"piece-{team}{code}.png")


def preview(folder, file, size=94):
    board = Image.new("RGBA", (size*8, size*8))
    position = ["wr wn wb wq wk wb wn wr", "wp wp wp . . wp wp wp", ". . . . . . . .",
                ". . . wp wp . . .", ". . . . bp . . .", ". . . . . . . .",
                "bp bp bp bp . bp bp bp", "br bn bb bq bk bb bn br"]
    for row,line in enumerate(position):
        for col, piece in enumerate(line.split()):
            x, y = col*size, row*size
            board.paste(("#f6e8cd", "#a47555")[(col+row)%2], (x,y,x+size,y+size))
            if piece != ".":
                with Image.open(folder / f"piece-{piece}.png") as sprite:
                    board.alpha_composite(sprite.resize((size,size), Image.Resampling.LANCZOS), (x,y))
    board.save(file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    generate(args.folder)
    if args.preview:
        preview(args.folder, args.preview)
