#!/usr/bin/env python3
"""Проверка целостности IPA ChessMatesRU без установки и распаковки.

python3 Tests/check_ipa.py --local Prebuilt/ChessMatesRU-test.ipa
python3 Tests/check_ipa.py build/ChessMatesRU-signed.ipa

Проверяются внутренние хеши, формат и идентификаторы. Сертификат Apple,
доверие к издателю, регистрация устройства и запуск требуют отдельной проверки.
Описание полей Mach-O и CodeDirectory см. в osfmk/kern/cs_blobs.h из Apple XNU.
"""
import argparse
import hashlib
import json
import plistlib
import re
import stat
import struct
import sys
import zipfile
from pathlib import Path

APP = "ChessMatesRU"
ROOT = "Payload/" + APP + ".app/"
SEAL = "_CodeSignature/CodeResources"
LOCAL_ID = "CHESS96RU1.local.chessmates.ru"
ALGORITHMS = {1: ("sha1", 20), 2: ("sha256", 32), 3: ("sha256", 20), 4: ("sha384", 48)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def signature(image):
    magic, cpu, subtype, kind, ncmds, size, flags = struct.unpack_from("<7I", image)
    require((magic, cpu, subtype & 0xFFFFFF, kind) == (0xFEEDFACE, 12, 9, 2),
            "Ожидается исполняемый Mach-O armv7.")
    require(flags & 0x200000, "Нет флага PIE.")
    cursor, end = 28, 28 + size
    require(end <= len(image), "Повреждён заголовок Mach-O.")
    os_versions, signatures = [], []
    for _ in range(ncmds):
        cmd, length = struct.unpack_from("<II", image, cursor)
        require(length >= 8 and length % 4 == 0 and cursor + length <= end,
                "Неверная длина команды Mach-O.")
        if cmd in (0x25, 0x1D):
            require(length == 16, "Повреждена команда версии iOS или подписи.")
            values = struct.unpack_from("<II", image, cursor + 8)
            if cmd == 0x25:
                os_versions.append(values[0])
            else:
                signatures.append(values)
        cursor += length
    require(cursor == end and os_versions == [0x60100], "В Mach-O ожидается iOS 6.1.")
    require(len(signatures) == 1, "Нужна одна встроенная подпись LC_CODE_SIGNATURE. Проверьте, подписан ли IPA.")
    offset, size = signatures[0]
    require(offset >= end and offset + size == len(image), "Неверные границы встроенной подписи.")
    data = image[offset:]
    magic, total, count = struct.unpack_from(">III", data)
    require(magic == 0xFADE0CC0 and 12 + count*8 <= total <= size, "Ошибка SuperBlob.")
    require(not any(data[total:]), "Ненулевые данные после SuperBlob.")
    blocks, ranges = {}, []
    for index in range(count):
        slot, start = struct.unpack_from(">II", data, 12 + index*8)
        require(slot not in blocks and 12 + count*8 <= start <= total-8, "Неверный индекс SuperBlob.")
        _, length = struct.unpack_from(">II", data, start)
        stop = start + length
        require(length >= 8 and stop <= total, "Неверная длина блока подписи.")
        blocks[slot] = data[start:stop]
        ranges.append((start, stop))
    ranges.sort()
    require(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])), "Блоки подписи пересекаются.")
    require(0 in blocks and 5 in blocks, "В подписи нет CodeDirectory или XML entitlements.")
    for slot, expected in ((2, 0xFADE0C01), (5, 0xFADE7171), (7, 0xFADE7172), (0x10000, 0xFADE0B01)):
        if slot in blocks:
            require(struct.unpack_from(">I", blocks[slot])[0] == expected, f"Неверный тип блока {slot}.")
    return image[:offset], blocks


def check_directory(cd, executable, bundle, special):
    fields = struct.unpack_from(">9I4BI", cd)
    magic, _, version, flags, hashes, ident, nspecial, pages, limit = fields[:9]
    width, kind, _, page_bits = fields[9:13]
    require(magic == 0xFADE0C02 and kind in ALGORITHMS, "Неверный формат CodeDirectory.")
    algorithm, expected = ALGORITHMS[kind]
    require(width == expected and page_bits <= 30, "Неверный размер хеша или страницы.")
    if version >= 0x20100:
        require(struct.unpack_from(">I", cd, 44)[0] == 0, "Ожидается непрерывное расположение страниц.")
    if version >= 0x20300 and limit == 0:
        limit = struct.unpack_from(">Q", cd, 56)[0]
    require(limit == len(executable), "Подпись не покрывает весь исполняемый код.")
    page_size = 1 << page_bits if page_bits else limit
    require(pages == (limit + page_size - 1) // page_size, "Неверное число страниц.")
    require(nspecial >= max(special) and 44 <= ident < hashes - width*nspecial
            and hashes + width*pages <= len(cd), "Неверные границы таблицы хешей.")
    name = cd[ident:hashes-width*nspecial].partition(b"\0")
    require(name[1] and name[0].decode("utf-8") == bundle, "CodeDirectory и Bundle ID различаются.")

    def verify(slot, data):
        at = hashes + slot*width
        digest = hashlib.new(algorithm, data).digest()[:width] if data is not None else bytes(width)
        require(cd[at:at+width] == digest, f"CodeDirectory {algorithm}, неверный хеш слота {slot}.")

    for i in range(pages):
        verify(i, executable[i*page_size:(i+1)*page_size])
    for i in range(1, nspecial+1):
        verify(-i, special.get(i))
    print(f"CodeDirectory {algorithm.upper()} — страниц {pages}, специальных слотов {nspecial}")
    return flags


def check_seal(z, names, data):
    seal = plistlib.loads(data)
    tables = [seal[key] for key in ("files", "files2") if key in seal]
    require(tables and all(isinstance(t, dict) for t in tables), "В CodeResources нет списка файлов.")
    covered = set().union(*tables)
    require(covered <= names, "В CodeResources указан отсутствующий файл.")
    excluded = {APP, "Info.plist", SEAL, "PkgInfo"}
    missing = names - covered - excluded
    require(not missing, "В CodeResources нет хеша файла " + next(iter(missing), ""))
    for name in sorted(covered):
        hashes = {}
        for table in tables:
            if name not in table:
                continue
            value = table[name]
            if isinstance(value, bytes):
                value = {"hash": value}
            require(isinstance(value, dict) and ("hash" in value or "hash2" in value),
                    f"В CodeResources нет хеша для {name}.")
            for key, alg in (("hash", "sha1"), ("hash2", "sha256")):
                if key in value:
                    require(alg not in hashes or hashes[alg] == value[key], f"Разные хеши для {name}.")
                    hashes[alg] = value[key]
        raw = z.read(ROOT + name)
        for alg, expected in hashes.items():
            require(hashlib.new(alg, raw).digest() == expected, f"CodeResources {alg} — изменён {name}.")
    for name in names - covered:
        z.read(ROOT + name)  # zipfile проверяет CRC при чтении до конца.
    print(f"ZIP и CodeResources — проверено файлов {len(names)}, в описи {len(covered)}")


def check(path, local):
    with zipfile.ZipFile(path) as z:
        names = set()
        for entry in z.infolist():
            full = entry.filename
            if full == "Payload/":
                continue
            require(full.startswith(ROOT) and "\\" not in full and
                    all(x not in ("", ".", "..") for x in full.rstrip("/").split("/")),
                    f"Неожиданный путь в IPA — {full}.")
            mode = entry.external_attr >> 16
            require(not stat.S_ISLNK(mode), "В сборке обнаружена символическая ссылка.")
            if entry.is_dir():
                continue
            name = full[len(ROOT):]
            require(name not in names and entry.file_size > 0, f"Дубликат или пустой файл — {name}.")
            names.add(name)
        require(APP in names and "Info.plist" in names, "Нет программы или Info.plist.")
        require((z.getinfo(ROOT + APP).external_attr >> 16) & 0o111, "Нет права запуска файла Mach-O.")
        plist = z.read(ROOT + "Info.plist")
        info = plistlib.loads(plist)
        bundle = info["CFBundleIdentifier"]
        require(info["CFBundleExecutable"] == APP and info["CFBundlePackageType"] == "APPL",
                "Неверная программа в Info.plist.")
        require(info["MinimumOSVersion"] == "6.1" and info["UIDeviceFamily"] == [1, 2],
                "Нужны MinimumOSVersion 6.1 и UIDeviceFamily [1, 2].")
        require(re.fullmatch(r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", bundle), "Неверный Bundle ID.")
        executable, blocks = signature(z.read(ROOT + APP))
        ent = plistlib.loads(blocks[5][8:])
        app_id = ent.get("application-identifier", "")
        prefix, _, suffix = app_id.partition(".")
        require(prefix and suffix == bundle, "application-identifier не совпадает с Bundle ID.")
        profile = "embedded.mobileprovision" in names
        if local or not profile:
            require(app_id == LOCAL_ID, f"Для тестовой версии ожидается {LOCAL_ID}.")
        require(SEAL in names, "В приложении нет _CodeSignature/CodeResources.")
        seal = z.read(ROOT + SEAL)
        special = {i: value for i, value in blocks.items() if 1 <= i < 0x1000}
        special.update({1: plist, 3: seal})
        print(f"Mach-O armv7, iOS 6.1, iPhone / iPad — {app_id}")
        for slot, cd in sorted(blocks.items()):
            if slot == 0 or 0x1000 <= slot < 0x1005:
                check_directory(cd, executable, bundle, special)
        if not local and profile:
            require(len(blocks.get(0x10000, b"")) > 8, "В сборке с профилем отсутствует CMS-подпись.")
        require({"GameData/Art/grid.json", "GameData/Art/board0.png", "GameData/Art/wizard.png",
                 "Icon.png", "Default.png", "GameData/en/10.wav", "GameData/ru/10.wav"} <= names,
                "Не хватает игровых ресурсов.")
        for fname, count in (("lessons", 28), ("puzzles", 71)):
            require(len(json.loads(z.read(ROOT + "GameData/" + fname + ".json"))) == count,
                    f"Неверное число записей в {fname}.json.")
        lines = json.loads(z.read(ROOT + "GameData/ru.json"))
        english = json.loads(z.read(ROOT + "GameData/en.json"))
        require(len(lines) == 1158 and lines.keys() == english.keys() and
                all(f"GameData/{lang}/{key}.wav" in names for key in lines for lang in ("ru", "en")),
                "Не хватает файлов озвучки или субтитров.")
        for folder, count in (("Flat", 12), ("Intro", 762), ("Reactions", 49), ("Gestures", 2007)):
            require(sum(n.startswith(f"GameData/{folder}/") and n.endswith(".png") for n in names) == count,
                    "Проверьте изображения в " + folder)
        require({"GameData/Gestures/wizard.json", "GameData/interface.json"} <= names, "Нет интерфейса или жестов.")
        check_seal(z, names, seal)
        print("Проверка внутренней целостности пройдена. Доверие к сертификату и запуск не проверялись.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Проверить структуру и целостность подписанного IPA Chess Mates RU.")
    cli.add_argument("ipa", type=Path)
    cli.add_argument("--local", action="store_true", help="Потребовать точный тестовый App ID " + LOCAL_ID)
    args = cli.parse_args()
    try:
        check(args.ipa, args.local)
    except Exception as error:
        sys.exit("Ошибка проверки — " + str(error))
