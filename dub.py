#!/usr/bin/env python3
"""Перезапись русских реплик из ru.json с локальной моделью Piper."""
import argparse
import json
import math
from pathlib import Path
import re
import tempfile
import wave


FILES = dict(zip("abcdefgh", "а бэ цэ дэ е эф жэ аш".split()))
RANKS = "один два три четыре пять шесть семь восемь".split()


def pronounce(text):
    text = text.replace("«", "").replace("»", "")
    return re.sub(
        r"\b([a-h])([1-8])\b",
        lambda m: FILES[m[1].lower()] + " " + RANKS[int(m[2]) - 1],
        text,
        flags=re.IGNORECASE,
    )


def unique_keys(items):
    result = {}
    for key, text in items:
        if key in result:
            raise ValueError(f"в JSON повторяется номер {key}")
        result[key] = text
    return result


def lines(path, ids):
    source = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(source, dict):
        raise ValueError("ожидается JSON со словарём реплик по номерам")
    result = {}
    for key, value in source.items():
        if not re.fullmatch(r"[0-9]+", key) or not isinstance(value, str):
            raise ValueError(f"неверная запись {key!r}")
        if value.strip() and value.strip() != "-":
            result[key] = value.strip()
    if ids:
        missing = set(ids) - result.keys()
        if missing:
            raise ValueError("нет текста для номеров " + ", ".join(sorted(missing)))
        result = {key: result[key] for key in ids}
    if not result:
        raise ValueError("в файле нет реплик для озвучивания")
    return result


def write_wav(voice, config, text, dest):
    # Не оставляем пустого файла взамен готового при прерывании синтеза.
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False, suffix=".wav") as temp:
        path = Path(temp.name)
    try:
        with wave.open(str(path), "wb") as stream:
            voice.synthesize_wav(pronounce(text), stream, syn_config=config)
        with wave.open(str(path), "rb") as stream:
            if not stream.getnframes() or stream.getcomptype() != "NONE":
                raise ValueError("Piper не вернул звуковые данные")
        path.replace(dest)
    finally:
        path.unlink(missing_ok=True)


def regenerate(args):
    phrases = lines(args.source, args.ids)
    model = args.model
    config_path = args.config or Path(str(model) + ".json")
    for path in (model, config_path):
        if not path.is_file():
            raise ValueError(f"файл модели не найден — {path}")
    if not math.isfinite(args.length_scale) or args.length_scale <= 0:
        raise ValueError("--length-scale должен быть положительным числом")
    try:
        from piper_tts import PiperVoice, SynthesisConfig
    except ImportError as error:
        raise ValueError(f"установи piper-tts==1.9.2 в активное окружение ({error})") from error
    args.output.mkdir(parents=True, exist_ok=True)
    voice = PiperVoice.load(model, config_path=config_path)
    config = SynthesisConfig(length_scale=args.length_scale)
    created = 0
    for index, (key, text) in enumerate(phrases.items(), 1):
        dest = args.output / f"{key}.wav"
        if dest.exists() and not args.replace:
            continue
        try:
            write_wav(voice, config, text, dest)
        except Exception as error:
            raise RuntimeError(f"реплика {key}: {error}") from error
        created += 1
        print(f"[{index}/{len(phrases)}] {dest.name}", flush=True)
    print(f"Записано: {created}. Пропущено готовых файлов: {len(phrases) - created}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="файл GameData/ru.json")
    parser.add_argument("model", type=Path, help="путь к локальной модели .onnx")
    parser.add_argument("output", type=Path, help="каталог для файлов WAV")
    parser.add_argument("--config", type=Path, help="путь к конфигурации, по умолчанию <модель>.onnx.json")
    parser.add_argument("--ids", nargs="+", metavar="ID", help="озвучить только эти номера")
    parser.add_argument("--length-scale", type=float, default=1.02, help="длительность речи, по умолчанию 1.02")
    parser.add_argument("--replace", action="store_true", help="заменить существующие WAV для выбранных реплик")
    args = parser.parse_args()
    try:
        regenerate(args)
    except (ValueError, RuntimeError, OSError, wave.Error) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
