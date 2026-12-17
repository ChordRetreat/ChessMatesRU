#!/usr/bin/env python3
"""Run python3 Tests/verify.py from the project. Python 3.6+, cc, no pip.
The host compiler runs Tests/test.c and verifies real lesson and puzzle moves.
On Windows use a Visual Studio Developer Command Prompt (cl.exe).
"""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import wave
import zlib

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'GameData'
SOURCE = ROOT / 'Source'
TESTS = ROOT / 'Tests'
UCI = re.compile(r'[a-h][1-8][a-h][1-8][qrbn]?')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(value, expected, label):
    require(value == expected, '{} — {}, ожидалось {}'.format(label, value, expected))


def unique_keys(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs), 'Повторяющийся ключ в JSON')
    return out


def load(name):
    return json.loads((DATA / (name + '.json')).read_text(encoding='utf-8-sig'),
                      object_pairs_hook=unique_keys)


def check_audio():
    text = load('ru')
    english = load('en')
    interface = load('interface')
    require(set(text) == set(english), 'Разные списки английских и русских реплик')
    require(all(v.strip() for v in english.values()), 'Пустые английские реплики')
    require(not any(re.search(r'\b(?:сер(?:ые|ых|ыми|ым|ой|ая|ого|ому|ую|ый|ое)|красн\w+)\b',
                              v, re.I) for v in text.values()), 'Старые названия сторон')
    src = (SOURCE / 'main.m').read_text(encoding='utf-8')
    labels = set(re.findall(r'T\(@"([^"]+)"\)', src))
    require(labels == set(interface), 'Переводы кнопок ' + str(labels ^ set(interface)))
    for k, v in interface.items():
        require(v.strip() and re.findall(r'%(?:@|lu|d)', k) == re.findall(r'%(?:@|lu|d)', v), k)
    print('Английские субтитры и {} строк интерфейса проверены.'.format(len(interface)))
    count(len(text), 1158, 'Русские субтитры')
    for key, value in text.items():
        require(key == str(int(key)) and re.search('[А-Яа-яЁё]', value),
                'Пустая или некорректная строка ' + key)
    clips = {}
    lengths = {}
    for lang, number, width in [('ru', 1158, 2), ('en', 1201, 1)]:
        files = [f for f in (DATA / lang).glob('*.wav') if not f.name.startswith('.')]
        count(len(files), number, 'Файлы ' + lang)
        clips[lang] = {p.stem for p in files}
        for path in files:
            try:
                require(path.name == str(int(path.stem)) + '.wav', str(path))
                with wave.open(str(path), 'rb') as wav:
                    frames, rate = wav.getnframes(), wav.getframerate()
                    require(wav.getnchannels() == 1 and wav.getsampwidth() == width
                            and wav.getcomptype() == 'NONE', 'Формат PCM')
                    require(frames > 0 and rate in (22050, 22254), 'Параметры звука')
                    if lang == 'en':
                        lengths[path.stem] = frames / rate
                    raw = wav.readframes(frames)
                    require(len(raw) == frames * width, 'Неполная запись')
            except (OSError, EOFError, ValueError, wave.Error) as exc:
                raise ValueError('{} — {}'.format(path, exc))
    require(clips['ru'] == set(text), 'Номера русских WAV и субтитров не совпадают')
    require(clips['ru'] <= clips['en'], 'У реплики отсутствует оригинал')
    # The archive can be left off a build-only Mac checkout.
    table = ROOT / 'Archive' / 'Реплики.tsv'
    if table.exists():
        entries = table.read_text(encoding='utf-8-sig').splitlines()[1:]
        count(len(entries), 1201, 'Реплики в архиве')
        available = set()
        for row in entries:
            key, library, sec, words = row.split('\t')
            require(library and key not in available and key in lengths, 'Запись ' + key)
            require(abs(float(sec) - lengths[key]) < .006, 'Длина звука ' + key)
            require(words == text.get(key, '[эффект или междометие]'),
                    'Различие перевода в архиве и приложении ' + key)
            available.add(key)
    print('Звук проверен. 1 201 оригинал, 1 158 русских записей и субтитров.')
    return clips


def check_art():
    grid = load('Art/grid')
    count(len(grid), 9, 'Линии сетки')
    for row in grid:
        count(len(row), 9, 'Вершины сетки')
        for x, y in row:
            require(0 <= x <= 640 and 0 <= y <= 480, 'Сетка вне доски')
        require(all(a[0] < b[0] for a, b in zip(row, row[1:])), 'Порядок столбцов')
    for a, b in zip(grid, grid[1:]):
        require(all(p[1] < q[1] for p, q in zip(a, b)), 'Порядок строк')
    names = set(load('Art/manifest'))
    for prefix, total in [('talk', 12), ('puff', 6), ('surprise', 6), ('cheer', 14)]:
        names.update(prefix + str(i) for i in range(total))
    names.update('turn-{}{}{}'.format(color, piece, frame)
                 for color in 'wb' for piece in 'kqrbn' for frame in range(8))
    names.update('piece-' + c + p for c in 'wb' for p in 'kqrbnp')
    names.update('board' + str(i) for i in range(7))
    names = {'Art/' + n for n in names}
    sizes = {}
    def series(key, num, size):
        sizes.update({key + str(i): size for i in range(num)})
    for c in 'wb':
        for p in 'kqrbnp':
            sizes['Flat/piece-' + c + p] = (160, 160)
    for k, n in [('fly', 49), ('dust', 41), ('wanda', 91), ('rug', 87), ('puff', 9),
                 ('carpet', 56), ('back', 14)]:
        series('Intro/' + k, n, (640, 480))
    names.update({'Intro/banner', 'Intro/wand', 'Intro/carpet'})
    series('Intro/nowand', 12, (129, 214))
    series('Reactions/whisper', 14, (136, 228))
    series('Reactions/dance', 35, (129, 218))
    gestures = load('Gestures/wizard')
    count(len(gestures), 1153, 'Жесты Вигби')
    require(all(gestures.values()), 'Отсутствуют кадры речи')
    ids = {idx for seq in gestures.values() for idx in seq}
    require(ids == set(range(2007)), 'Неверные номера кадров Вигби')
    series('Gestures/w', len(ids), (160, 244))
    for k in (10, 13, 20, 32340, 32350, 30, 30450, 40, 50, 60):
        series('Intro/s{}-'.format(k), len(gestures[str(k)]), (160, 244))
    names.update(sizes)
    for name in sorted(names):
        path = DATA / (name + '.png')
        raw = path.read_bytes()
        if name in sizes:
            count(struct.unpack_from('>2I', raw, 16), sizes[name], name)
        require(raw[:8] == b'\x89PNG\r\n\x1a\n', str(path))
        pos = 8
        chunks = []
        while pos + 12 <= len(raw):
            size = struct.unpack_from('>I', raw, pos)[0]
            end = pos + 8 + size
            require(end + 4 <= len(raw), 'Оборван PNG ' + name)
            crc = struct.unpack_from('>I', raw, end)[0]
            require(crc == zlib.crc32(raw[pos + 4:end]), 'CRC в PNG ' + name)
            chunks.append(raw[pos + 4:pos + 8])
            pos = end + 4
        require(pos == len(raw) and chunks and chunks[0] == b'IHDR'
                and chunks[-1] == b'IEND' and b'IDAT' in chunks, 'Структура PNG ' + name)
    print('Проверены сетка доски и {} изображений.'.format(len(names)))


def voices(obj, target, where):
    if isinstance(obj, dict):
        for value in obj.values():
            voices(value, target, where)
    elif isinstance(obj, list):
        for value in obj:
            voices(value, target, where)
    else:
        require(type(obj) is int and obj > 0, 'Неверный номер звука ' + where)
        target.add(str(obj))


def fen_for_card(board, lesson):
    ranks = [board[8*r:8*r+8] for r in range(7, -1, -1)]
    layout = '/'.join(re.sub(r'\.+', lambda m: str(len(m.group())), row)
                      for row in ranks)
    return '{} w {} {} 0 1'.format(layout, 'K' if lesson == 27 else '-',
                                  'e6' if lesson == 29 else '-')


def square(coord):
    return ord(coord[0]) - ord('a') + 8 * (int(coord[1]) - 1)


def check_lessons(refs, rows):
    lessons = load('lessons')
    expected = list(range(10, 30)) + [50] + list(range(100, 800, 100))
    require([lesson['id'] for lesson in lessons] == expected, 'Состав или порядок уроков')
    cards = interactive = total = free = 0
    for lesson in lessons:
        number = lesson['id']
        require(lesson['steps'], 'Пустой урок ' + str(number))
        for i, card in enumerate(lesson['steps']):
            key = 'L{}-{}'.format(number, i + 1)
            cards += 1
            voices(card['voice'], refs, key)
            voices(card.get('help', []), refs, key)
            board = card['board']
            require(re.fullmatch('[.PNBRQKpnbrqk]{64}', board), 'Доска ' + key)
            if 'arrow' in card:
                count(len(card['arrow']), 2, key)
            for s in card.get('lights', []) + card.get('arrow', []):
                require(type(s) is int and 0 <= s < 64, 'Поле доски ' + key)
            if 'moves' not in card:
                continue
            interactive += 1
            moves = card['moves']
            require(moves and len(set(moves)) == len(moves), 'Варианты ' + key)
            for move in moves:
                total += 1
                require(UCI.fullmatch(move), key + ' ' + str(move))
                origin, dest = square(move[:2]), square(move[2:4])
                require(board[origin] in 'PNBRQK' and board[dest] in '.pnbrq',
                        'Начальное поле или цель ' + key + ' ' + move)
                # The introduction teaches dragging. Lesson 23 sets up a board.
                if number in (10, 23):
                    free += 1
                    target = 'RNBQKBNR'
                    if number == 23:
                        require(dest < 8 and target[dest] == board[origin], key)
                    else:
                        require(move[:2] == 'd4' and board[dest] == '.', key)
                    continue
                if number == 28 and len(move) == 4:
                    move += 'q'
                rows.append((key, 'M' if number == 25 else '-',
                             fen_for_card(board, number), [move]))
    count((cards, interactive, total, free), (329, 43, 150, 71), 'Карточки и ввод')
    print('28 уроков, 329 карточек, 43 с заданиями. Из 150 вариантов ввода '
          '71 относится к переносу и расстановке, 79 проверит шахматный движок.')


def check_puzzles(refs, rows):
    puzzles = load('puzzles')
    expected = [n*100+i for n, length in enumerate([10, 11, 9, 9, 10, 6, 16], 1)
                for i in range(1, length + 1)]
    require([p['id'] for p in puzzles] == expected, 'Состав или порядок задач')
    examples = turns = paths = plies = mates = 0
    for p in puzzles:
        number = p['id']
        key = 'P' + str(number)
        count(p['topic'], number // 100, key)
        examples += p['example']
        turns += p['turns']
        count(len(p['steps']), p['turns'], key)
        require(p['turns'] in (1, 2) and p['intro'] and p['lines'], key)
        require(len(p['fen']) < 120 and re.fullmatch(r'[KQRBNPkqrbnp1-8/]+ w - - 0 1', p['fen']), key)
        if not p['example']:
            require(p['fen'].count('k') == p['fen'].count('K') == 1, key)
        voices(p['intro'], refs, key)
        voices(p['steps'], refs, key)
        voices(p.get('complete', []), refs, key)
        for i, line in enumerate(p['lines']):
            require(2*p['turns']-1 <= len(line) <= 16 and
                    all(UCI.fullmatch(m) for m in line), 'Линия ' + key)
            paths += 1
            plies += len(line)
            mates += p['topic'] == 7
            rows.append((key + '-' + str(i+1), 'M' if p['topic'] == 7 else '-',
                         p['fen'], line))
        for i, step in enumerate(p['steps']):
            require(step['help'] and step['wrong'] and step['illegal'], key)
            if 'okByMove' in step:
                require(set(step['okByMove']) == {line[i*2] for line in p['lines']}, key)
    count((examples, turns, paths, plies, mates), (16, 98, 89, 219, 16),
          'Примеры, ходы игрока, варианты, полуходы и маты')
    print('71 задание, включая 16 учебных примеров. 98 ходов игрока, '
          '89 вариантов, 219 полуходов и 16 матовых финалов.')


def engine(rows):
    # No SDK or cross-compilation is required. Build and run on this host.
    with tempfile.TemporaryDirectory(prefix='cmverify-') as tmp:
        for unit in ('test', 'verify_lines'):
            exe = Path(tmp) / (unit + ('.exe' if os.name == 'nt' else ''))
            sources = [str(SOURCE / 'cm_chess.c'), str(TESTS / (unit + '.c'))]
            if os.name == 'nt':
                cmd = ['cl.exe', '/nologo', '/O2', '/std:c11', '/utf-8',
                       '/I' + str(SOURCE)] + sources + ['/Fe:' + str(exe)]
            else:
                cmd = ['cc', '-std=c99', '-O2', '-I', str(SOURCE)] + sources + ['-o', str(exe)]
            subprocess.run(cmd, check=True, cwd=tmp)
            if unit == 'test':
                subprocess.run([str(exe)], check=True, cwd=tmp)
            else:
                payload = ''.join('{}\t{}\t{}\t{}\n'.format(k, goal, fen, ' '.join(line))
                                  for k, goal, fen, line in rows)
                result = subprocess.run([str(exe)], input=payload.encode('ascii'),
                                        check=True, cwd=tmp, stdout=subprocess.PIPE)
                report = result.stdout.decode('ascii').strip()
                require(report == '20 opening moves, 168 paths, 298 plies, 18 mates', report)
                print(report)


def main():
    clips = check_audio()
    check_art()
    refs, rows = set(), []
    check_lessons(refs, rows)
    check_puzzles(refs, rows)
    count(len(refs), 998, 'Номера звуков в заданиях и уроках')
    require(refs <= clips['en'], 'Нет звуков ' + str(sorted(refs - clips['en'])))
    require(refs - clips['ru'] == {'30360', '30450'},
            'Нет русских голосов ' + str(sorted(refs - clips['ru'])))
    print('Все 998 звуков в заданиях и уроках найдены. '
          '30360 и 30450 — оригинальные междометия.', flush=True)
    engine(rows)
    print('Проверка данных и шахматного движка завершена. '
          'Интерфейс и запуск на устройстве проверяются отдельно.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('Ошибка проверки — {}'.format(exc), file=sys.stderr)
        sys.exit(1)

