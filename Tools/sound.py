#!/usr/bin/env python3
"""Извлечение звука с диска Chess Mates 1996. Нужна только стандартная библиотека."""
import argparse
import collections
import csv
import hashlib
import math
from pathlib import Path
import struct
import wave


def require(ok, message):
    if not ok:
        raise ValueError(message)


def entries(path):
    """Индексы в таблице с нуля. Смещения в отчёте отсчитываются от начала файла."""
    data = path.read_bytes()
    require(len(data) >= 168, "нет заголовка PRX")
    count, = struct.unpack_from(">H", data, 140)
    table_end = 168 + 24 * count
    require(table_end <= len(data), "обрезанная таблица PRX")
    base = data.find(b"PRS Format Resource File", table_end)
    if base < 0:
        base = data.find(b"SOUND.rsrc", table_end)
    require(base >= 0, "не найден блок ресурсов Chess Mates")
    for slot in range(count):
        offset, kind, number, flags, size = struct.unpack_from(
            ">I4sHHI", data, 168 + slot * 24 + 8
        )
        if kind not in (b"Aif ", b"snd "):
            continue
        start = base + offset
        require(start + size <= len(data), f"выход за конец PRX, запись {slot}")
        yield slot, kind.decode("ascii").strip(), number, flags, start, data[start:start + size]


def decode_aiff(data):
    """Звуки Aif на этом диске записаны как AIFF с несжатым знаковым PCM."""
    require(data[:4] == b"FORM" and data[8:12] == b"AIFF", "ожидается FORM AIFF")
    end = int.from_bytes(data[4:8], "big") + 8
    require(end <= len(data), "обрезанный FORM")
    p, comm, ssnd = 12, None, None
    while p + 8 <= end:
        kind, length = struct.unpack_from(">4sI", data, p)
        p += 8
        require(p + length <= end, "обрезанный блок AIFF")
        if kind == b"COMM":
            comm = data[p:p + length]
        elif kind == b"SSND":
            ssnd = data[p:p + length]
        p += length + (length & 1)
    require(comm and len(comm) >= 18 and ssnd and len(ssnd) >= 8,
            "в AIFF нет полного COMM или SSND")
    channels, frames, bits, exponent, mantissa = struct.unpack_from(">HIHHQ", comm)
    require(0 < exponent < 32767 and mantissa > 0, "неверная частота AIFF")
    rate = round(math.ldexp(mantissa, exponent - 16383 - 63))
    require(channels == 1 and bits == 8 and 0 < rate <= 192000,
            f"неподдерживаемый формат AIFF ({channels} каналов, {bits} бит, {rate} Гц)")
    skip = 8 + int.from_bytes(ssnd[:4], "big")
    require(frames > 0 and skip + frames <= len(ssnd), "неверная длина SSND")
    # В AIFF ноль соответствует 0x00, в 8-битном WAV — 0x80.
    return rate, ssnd[skip:skip + frames].translate(SIGNED_TO_UNSIGNED)


SIGNED_TO_UNSIGNED = bytes(i ^ 128 for i in range(256))


def decode_snd(data):
    """В SOUND.PRX свой короткий заголовок типа 4, затем 8-битный unsigned PCM."""
    require(len(data) >= 8, "нет заголовка snd")
    tag, count, rate = struct.unpack_from(">HIH", data)
    require(tag == 4 and rate and count and len(data) == count + 8,
            "неподдерживаемый заголовок snd или длина PCM")
    return rate, data[8:]


def extract(source, output):
    if source.is_dir():
        files = sorted((p for p in source.iterdir() if p.is_file()
                        and p.suffix.lower() == ".prx" and not p.name.startswith(".")),
                       key=lambda p: p.name)
    else:
        files = [source] if source.is_file() else []
    require(files, "не найдено ни одного PRX")
    output.mkdir(parents=True, exist_ok=True)
    require(not any(output.iterdir()), "выбери новую или пустую папку для результата")
    counts = collections.Counter()
    variants = collections.defaultdict(set)
    rows = []
    for path in files:
        try:
            for slot, kind, number, flags, start, data in entries(path):
                try:
                    rate, pcm = (decode_aiff if kind == "Aif" else decode_snd)(data)
                except (ValueError, OverflowError, struct.error) as error:
                    raise ValueError(f"{kind} {number}, запись {slot}: {error}") from error
                parent = output / kind / path.stem
                parent.mkdir(parents=True, exist_ok=True)
                dest = parent / f"{number}.wav"
                if dest.exists():
                    dest = parent / f"{number}-{slot}.wav"
                with dest.open("xb") as stream, wave.open(stream, "wb") as wav:
                    wav.setparams((1, 1, rate, 0, "NONE", ""))
                    wav.writeframes(pcm)
                digest = hashlib.sha256(pcm).hexdigest()
                variants[kind, number].add((rate, digest))
                counts[kind] += 1
                rows.append([path.name, slot, kind, number, flags, start, len(data),
                             rate, len(pcm), f"{len(pcm) / rate:.5f}",
                             dest.relative_to(output).as_posix(),
                             hashlib.sha256(data).hexdigest(), digest])
        except ValueError as error:
            raise ValueError(f"{path.name}: {error}") from error
    require(rows, "в выбранных файлах нет звуков Aif или snd")
    with (output / "clips.tsv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["source", "slot", "type", "id", "flags", "offset", "size",
                         "hz", "frames", "seconds", "wav", "resource_sha256", "pcm_sha256"])
        writer.writerows(rows)
    print(f"Готово. Файлов PRX: {len(files)}. Aif: {counts['Aif']}. snd: {counts['snd']}.")
    for (kind, number), versions in sorted(variants.items()):
        if len(versions) > 1:
            print(f"{kind} {number}: вариантов звучания {len(versions)}. Сохранены все.")
    print(output / "clips.tsv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="папка с PRX или отдельный файл PRX")
    parser.add_argument("output", type=Path, help="новая или пустая папка для WAV и clips.tsv")
    args = parser.parse_args()
    try:
        extract(args.source, args.output)
    except (ValueError, OSError, wave.Error) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
